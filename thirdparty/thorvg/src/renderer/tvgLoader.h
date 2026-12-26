/*
 * Copyright (c) 2020 - 2026 ThorVG project. All rights reserved.

 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:

 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.

 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

#ifndef _TVG_LOADER_H_
#define _TVG_LOADER_H_

#include <atomic>
#ifdef _MSC_VER
    #include <share.h>
#endif
#include "tvgCommon.h"
#include "tvgRender.h"
#include "tvgInlist.h"
#include "tvgStr.h"
#include "tvgAccessor.h"

namespace tvg
{

struct AssetResolver
{
    std::function<bool(Paint* paint, const char* src, void* data)> func;
    void* data;
    bool fallback;
};

// Specifying how ownership of supplied data is handled.
enum struct Ownership : uint8_t
{
    Borrow,   ///< The data remains owned by the caller and must stay valid while in use. (do not free it)
    Copy,     ///< The data is copied, and the caller retains ownership of the original. (must free it)
    Transfer  ///< Ownership of the data is transferred to the loaders. (must free it)
};

struct LoaderOps
{
    Type caller;  // which requests this?
    Ownership owner;
    bool cacheable = true;
};

struct PictureOps : LoaderOps
{
    AssetResolver* resolver;
    const char* rpath;  // decide the relative path file if the file is loaded from memory
    bool accessible;    // allow the accessor

    PictureOps(Ownership p_owner, AssetResolver* p_resolver, const char* p_rpath, bool p_accessible) :
        LoaderOps{Type::Picture, p_owner, !p_resolver}, resolver(p_resolver), rpath(p_rpath), accessible(p_accessible) {}
};

struct Loader
{
    INLIST_ITEM(Loader);

    // Use either hashkey(data) or hashpath(path)
    uintptr_t hashkey = 0;
    char* hashpath = nullptr;

    FileType type;               // current loader file type
    atomic<uint16_t> sharing{};  // reference count
    Ownership owner = Ownership::Borrow;
    bool readied = false;        // read done already
    bool cached = false;         // cached for sharing

    Loader(FileType p_type) : type(p_type) {}

    virtual ~Loader()
    {
        tvg::free(hashpath);
    }

    bool cache(uintptr_t data)
    {
        if (!cacheable()) return false;
        hashkey = data;
        cached = true;
        return true;
    }

    bool cache(const char* path)
    {
        if (!cacheable()) return false;
        hashpath = tvg::duplicate(path);
        cached = true;
        return true;
    }

    virtual Result open([[maybe_unused]] const char* path, [[maybe_unused]] const LoaderOps& ops) { return Result::NonSupport; }
    virtual Result open([[maybe_unused]] const char* data, [[maybe_unused]] uint32_t size, [[maybe_unused]] const LoaderOps& ops) { return Result::NonSupport; }
    virtual bool resize([[maybe_unused]] Paint* paint, [[maybe_unused]] float w, [[maybe_unused]] float h) { return false; }
    virtual bool sync() { return false; };  // finish immediately if any async update jobs, return true if something has been updated.
    virtual bool cacheable() { return true; }

    virtual bool read()
    {
        if (readied) return false;
        readied = true;
        return true;
    }

    virtual bool close()
    {
        if (sharing == 0) return true;
        --sharing;
        return false;
    }

    char* open([[maybe_unused]] const char* path, [[maybe_unused]] uint32_t& size, [[maybe_unused]] bool text = false)
    {
#ifdef THORVG_FILE_IO_SUPPORT
#ifdef _MSC_VER
        auto f = _fsopen(path, text ? "r" : "rb", _SH_DENYNO);  // what fopen does on MSVC, without the C4996 deprecation
#else
        auto f = fopen(path, text ? "r" : "rb");
#endif
        if (!f) return nullptr;

        fseek(f, 0, SEEK_END);

        size = ftell(f);
        if (size == 0) {
            fclose(f);
            return nullptr;
        }

        auto content = tvg::malloc<char>(sizeof(char) * (text ? size + 1 : size));
        fseek(f, 0, SEEK_SET);
        size = static_cast<uint32_t>(fread(content, sizeof(char), size, f));  // at most the requested uint32_t size
        if (text) content[size] = '\0';

        fclose(f);

        return content;
#else
        return nullptr;
#endif
    }
};

struct ImageLoader : Loader
{
    float w = 0, h = 0;  // default image size
    bool playable;       // true if this loader supports playback

    ImageLoader(FileType p_type, bool p_playable = false) : Loader(p_type), playable(p_playable) {}

    virtual const AccessorEntity* access([[maybe_unused]] uint32_t id) { return nullptr; }
    virtual void access([[maybe_unused]] AccessorCallback& cb) {}
    virtual Paint* paint() { return nullptr; }
    virtual RenderSurface* bitmap() { return nullptr; }
};

struct BitmapLoader : ImageLoader
{
    static atomic<ColorSpace> cs;  // desired value

    RenderSurface surface;

    BitmapLoader(FileType p_type, bool p_playable = false) : ImageLoader(p_type, p_playable) {}

    RenderSurface* bitmap() override
    {
        return surface.data ? &surface : nullptr;
    }
};

struct AnimLoader : ImageLoader
{
    float segmentBegin = 0.0f;
    float segmentEnd = 0.0f;

    AnimLoader(FileType p_type) : ImageLoader(p_type, true) {}
    virtual ~AnimLoader() {}

    virtual bool frame(float no) = 0;  // set the current frame number
    virtual float totalFrame() { return segmentEnd - segmentBegin; }  // return the total frame count
    virtual float curFrame() = 0;  // return the current frame number
    virtual float duration() = 0;  // return the animation duration in seconds
    virtual Result segment(float begin, float end) = 0;

    void segment(float* begin, float* end)
    {
        if (begin) *begin = segmentBegin;
        if (end) *end = segmentEnd;
    }
};

struct FontMetrics
{
    Point size;  // text width, height
    float scale;
    Point align{}, box{}, spacing{1.0f, 1.0f};
    float fontSize = 0.0f;
    uint32_t lines = 1;  // line count
    uint32_t length = 0;  // output glyph count
    TextWrap wrap = TextWrap::None;

    void* engine = nullptr;  // engine extension

    ~FontMetrics()
    {
        tvg::free(engine);
    }
};

struct FontLoader : Loader
{
    static constexpr const float DPI = 96.0f / 72.0f;  // dpi base?

    char* name = nullptr;

    FontLoader(FileType p_type) : Loader(p_type) {}

    using Loader::read;

    virtual bool get(FontMetrics& fm, char* text, uint32_t len, RenderPath& out) = 0;
    virtual void transform(Paint* paint, FontMetrics& fm, float italicShear) = 0;
    virtual void release(FontMetrics& fm) = 0;
    virtual void metrics(const FontMetrics& fm, TextMetrics& out) = 0;
    virtual bool metrics(const FontMetrics& fm, const char* ch, GlyphMetrics& out, const char** next) = 0;
    virtual void copy(const FontMetrics& in, FontMetrics& out) = 0;
};
}

#endif //_TVG_LOADER_H_
