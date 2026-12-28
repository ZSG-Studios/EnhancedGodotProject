#ifndef OT_LAYOUT_GSUB_COMMON_HH
#define OT_LAYOUT_GSUB_COMMON_HH

#include "../../../hb-serialize.hh"
#include "../../../hb-ot-layout-gsubgpos.hh"

namespace OT {
namespace Layout {
namespace GSUB_impl {

template<typename Iterator>
static void SingleSubst_serialize (hb_serialize_context_t *c,
                                   Iterator it);

/* Serializes glyph ids into an array of GlyphID fields.  Every id must fit
 * the field; one that does not is an overflow error, not a truncated id. */
template <typename GlyphID, typename ArrayType, typename Iterator>
static inline bool serialize_glyph_array (hb_serialize_context_t *c,
                                          ArrayType &array,
                                          Iterator glyphs)
{
  using glyph_t = typename GlyphID::type;
  /* The field's byte size, not glyph_t, bounds the id: HBGlyphID24 stores
   * a uint32_t in 3 bytes. */
  for (hb_codepoint_t g : glyphs)
    if (unlikely (static_cast<uint64_t> (g) >> (8u * GlyphID::static_size)))
    {
      c->err (HB_SERIALIZE_ERROR_INT_OVERFLOW);
      return false;
    }
  return array.serialize (c, + glyphs
                             | hb_map ([] (hb_codepoint_t g) { return static_cast<glyph_t> (g); }));
}

}
}
}

#endif /* OT_LAYOUT_GSUB_COMMON_HH */
