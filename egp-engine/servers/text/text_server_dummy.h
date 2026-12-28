/**************************************************************************/
/*  text_server_dummy.h                                                   */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

#include "servers/text/text_server_extension.h"

/*************************************************************************/

class TextServerDummy : public TextServerExtension {
	GDCLASS(TextServerDummy, TextServerExtension);
	_THREAD_SAFE_CLASS_

public:
	virtual bool has_feature([[maybe_unused]] Feature p_feature) const override { return false; }
	virtual String get_name() const override { return "Dummy"; }
	virtual String get_short_name() const override { return "dummy"; }
	virtual int64_t get_features() const override { return 0; }
	virtual void free_rid([[maybe_unused]] const RID &p_rid) override {}
	virtual bool has([[maybe_unused]] const RID &p_rid) override { return false; }

	virtual RID create_font() override { return RID(); }
	virtual void font_set_fixed_size([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_fixed_size) override {}
	virtual int64_t font_get_fixed_size([[maybe_unused]] const RID &p_font_rid) const override { return 0; }
	virtual void font_set_fixed_size_scale_mode([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] TextServer::FixedSizeScaleMode p_fixed_size_scale_mode) override {}
	virtual TextServer::FixedSizeScaleMode font_get_fixed_size_scale_mode([[maybe_unused]] const RID &p_font_rid) const override { return FIXED_SIZE_SCALE_DISABLE; }
	virtual TypedArray<Vector2i> font_get_size_cache_list([[maybe_unused]] const RID &p_font_rid) const override { return TypedArray<Vector2i>(); }
	virtual TypedArray<Dictionary> font_get_size_cache_info([[maybe_unused]] const RID &p_font_rid) const override { return TypedArray<Dictionary>(); }
	virtual void font_clear_size_cache([[maybe_unused]] const RID &p_font_rid) override {}
	virtual void font_remove_size_cache([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size) override {}
	virtual void font_set_ascent([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] double p_ascent) override {}
	virtual double font_get_ascent([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size) const override { return 0; }
	virtual void font_set_descent([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] double p_descent) override {}
	virtual double font_get_descent([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size) const override { return 0; }
	virtual void font_set_underline_position([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] double p_underline_position) override {}
	virtual double font_get_underline_position([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size) const override { return 0; }
	virtual void font_set_underline_thickness([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] double p_underline_thickness) override {}
	virtual double font_get_underline_thickness([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size) const override { return 0; }
	virtual void font_set_scale([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] double p_scale) override {}
	virtual double font_get_scale([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size) const override { return 0; }
	virtual int64_t font_get_texture_count([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size) const override { return 0; }
	virtual void font_clear_textures([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size) override {}
	virtual void font_remove_texture([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_texture_index) override {}
	virtual void font_set_texture_image([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_texture_index, [[maybe_unused]] const Ref<Image> &p_image) override {}
	virtual Ref<Image> font_get_texture_image([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_texture_index) const override { return Ref<Image>(); }
	virtual PackedInt32Array font_get_glyph_list([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size) const override { return PackedInt32Array(); }
	virtual void font_clear_glyphs([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size) override {}
	virtual void font_remove_glyph([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) override {}
	virtual Vector2 font_get_glyph_advance([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] int64_t p_glyph) const override { return Vector2(); }
	virtual void font_set_glyph_advance([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] int64_t p_glyph, [[maybe_unused]] const Vector2 &p_advance) override {}
	virtual Vector2 font_get_glyph_offset([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return Vector2(); }
	virtual void font_set_glyph_offset([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph, [[maybe_unused]] const Vector2 &p_offset) override {}
	virtual Vector2 font_get_glyph_size([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return Vector2(); }
	virtual void font_set_glyph_size([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph, [[maybe_unused]] const Vector2 &p_gl_size) override {}
	virtual Rect2 font_get_glyph_uv_rect([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return Rect2(); }
	virtual void font_set_glyph_uv_rect([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph, [[maybe_unused]] const Rect2 &p_uv_rect) override {}
	virtual int64_t font_get_glyph_texture_idx([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return 0; }
	virtual void font_set_glyph_texture_idx([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph, [[maybe_unused]] int64_t p_texture_idx) override {}
	virtual RID font_get_glyph_texture_rid([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return RID(); }
	virtual Size2 font_get_glyph_texture_size([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const Vector2i &p_size, [[maybe_unused]] int64_t p_glyph) const override { return Size2(); }
	virtual int64_t font_get_glyph_index([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] int64_t p_char, [[maybe_unused]] int64_t p_variation_selector) const override { return 0; }
	virtual int64_t font_get_char_from_glyph_index([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_size, [[maybe_unused]] int64_t p_glyph_index) const override { return 0; }
	virtual bool font_has_char([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] int64_t p_char) const override { return false; }
	virtual String font_get_supported_chars([[maybe_unused]] const RID &p_font_rid) const override { return String(); }
	virtual PackedInt32Array font_get_supported_glyphs([[maybe_unused]] const RID &p_font_rid) const override { return PackedInt32Array(); }
	virtual void font_draw_glyph([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const RID &p_canvas, [[maybe_unused]] int64_t p_size, [[maybe_unused]] const Vector2 &p_pos, [[maybe_unused]] int64_t p_index, [[maybe_unused]] const Color &p_color, [[maybe_unused]] float p_oversampling) const override {}
	virtual void font_draw_glyph_outline([[maybe_unused]] const RID &p_font_rid, [[maybe_unused]] const RID &p_canvas, [[maybe_unused]] int64_t p_size, [[maybe_unused]] int64_t p_outline_size, [[maybe_unused]] const Vector2 &p_pos, [[maybe_unused]] int64_t p_index, [[maybe_unused]] const Color &p_color, [[maybe_unused]] float p_oversampling) const override {}

	virtual RID create_shaped_text([[maybe_unused]] TextServer::Direction p_direction, [[maybe_unused]] TextServer::Orientation p_orientation) override { return RID(); }
	virtual void shaped_text_clear([[maybe_unused]] const RID &p_shaped) override {}
	virtual RID shaped_text_duplicate([[maybe_unused]] const RID &p_shaped) override { return RID(); }
	virtual bool shaped_text_add_string([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const String &p_text, [[maybe_unused]] const TypedArray<RID> &p_fonts, [[maybe_unused]] int64_t p_size, [[maybe_unused]] const Dictionary &p_opentype_features, [[maybe_unused]] const String &p_language, [[maybe_unused]] const Variant &p_meta) override { return false; }
	virtual bool shaped_text_add_object([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key, [[maybe_unused]] const Size2 &p_size, [[maybe_unused]] InlineAlignment p_inline_align, [[maybe_unused]] int64_t p_length, [[maybe_unused]] double p_baseline) override { return false; }
	virtual bool shaped_text_resize_object([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key, [[maybe_unused]] const Size2 &p_size, [[maybe_unused]] InlineAlignment p_inline_align, [[maybe_unused]] double p_baseline) override { return false; }
	virtual bool shaped_text_has_object([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key) const override { return false; }
	virtual int64_t shaped_get_span_count([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual Variant shaped_get_span_meta([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] int64_t p_index) const override { return Variant(); }
	virtual Variant shaped_get_span_embedded_object([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] int64_t p_index) const override { return Variant(); }
	virtual void shaped_set_span_update_font([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] int64_t p_index, [[maybe_unused]] const TypedArray<RID> &p_fonts, [[maybe_unused]] int64_t p_size, [[maybe_unused]] const Dictionary &p_opentype_features) override {}
	virtual RID shaped_text_substr([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] int64_t p_start, [[maybe_unused]] int64_t p_length) const override { return RID(); }
	virtual RID shaped_text_get_parent([[maybe_unused]] const RID &p_shaped) const override { return RID(); }
	virtual bool shaped_text_shape([[maybe_unused]] const RID &p_shaped) override { return false; }
	virtual bool shaped_text_is_ready([[maybe_unused]] const RID &p_shaped) const override { return false; }
	virtual const Glyph *shaped_text_get_glyphs([[maybe_unused]] const RID &p_shaped) const override { return nullptr; }
	virtual const Glyph *shaped_text_sort_logical([[maybe_unused]] const RID &p_shaped) override { return nullptr; }
	virtual int64_t shaped_text_get_glyph_count([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual Vector2i shaped_text_get_range([[maybe_unused]] const RID &p_shaped) const override { return Vector2i(); }
	virtual int64_t shaped_text_get_trim_pos([[maybe_unused]] const RID &p_shaped) const override { return -1; }
	virtual int64_t shaped_text_get_ellipsis_pos([[maybe_unused]] const RID &p_shaped) const override { return -1; }
	virtual const Glyph *shaped_text_get_ellipsis_glyphs([[maybe_unused]] const RID &p_shaped) const override { return nullptr; }
	virtual int64_t shaped_text_get_ellipsis_glyph_count([[maybe_unused]] const RID &p_shaped) const override { return -1; }
	virtual Array shaped_text_get_objects([[maybe_unused]] const RID &p_shaped) const override { return Array(); }
	virtual Rect2 shaped_text_get_object_rect([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key) const override { return Rect2(); }
	virtual Vector2i shaped_text_get_object_range([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key) const override { return Vector2i(); }
	virtual int64_t shaped_text_get_object_glyph([[maybe_unused]] const RID &p_shaped, [[maybe_unused]] const Variant &p_key) const override { return -1; }
	virtual Size2 shaped_text_get_size([[maybe_unused]] const RID &p_shaped) const override { return Size2(); }
	virtual double shaped_text_get_ascent([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual double shaped_text_get_descent([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual double shaped_text_get_width([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual double shaped_text_get_underline_position([[maybe_unused]] const RID &p_shaped) const override { return 0; }
	virtual double shaped_text_get_underline_thickness([[maybe_unused]] const RID &p_shaped) const override { return 0; }
};
