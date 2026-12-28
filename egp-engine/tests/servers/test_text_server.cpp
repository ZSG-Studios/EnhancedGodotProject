/**************************************************************************/
/*  test_text_server.cpp                                                  */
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

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_text_server)

#ifdef TOOLS_ENABLED

#include "core/templates/local_vector.h"
#include "core/variant/typed_array.h"
#include "editor/themes/builtin_fonts.gen.h"
#include "servers/text/text_server.h"
#include "servers/text/text_server_extension.h"

namespace TestTextServer {

// One grapheme of a split cluster: its characters [start, end), its head's flags, and its glyphs' total advance.
struct ClusterPart {
	int start = 0;
	int end = 0;
	int flags = 0;
	double advance = 0.0;
};

// Orders graphemes by their first character.
struct CompareStart {
	bool operator()(const ClusterPart &p_a, const ClusterPart &p_b) const { return p_a.start < p_b.start; }
};

// Shapes p_prefix, then a base character followed by 300 copies of a combining mark, then p_suffix. The base's cluster
// has more glyphs than Glyph::count's 8 bits hold, so it is split into parts of at most 255 glyphs, each with its own
// characters. Every glyph must be kept, every part after the first must carry GRAPHEME_IS_CLUSTER_PART, and everything
// that walks graphemes must treat the parts as one grapheme (EGP-Review r83a, r108): carets, selection, grapheme bounds
// and steps, hit testing, line and word breaks, break flags and inserts, justification, and overrun trimming.
// p_min_marks is how many mark glyphs must be there (a base and its first mark may compose into one glyph).
static void check_long_cluster(const Ref<TextServer> &p_ts, const uint8_t *p_font_data, int64_t p_font_size, const String &p_prefix, char32_t p_base, char32_t p_mark, int p_min_marks, const String &p_suffix, bool p_rtl) {
	constexpr int MARKS = 300;
	const int cluster_start = p_prefix.length();
	const int cluster_end = cluster_start + 1 + MARKS; // The cluster holds the characters [cluster_start, cluster_end).
	CAPTURE(cluster_start);
	CAPTURE(cluster_end);

	RID font1 = p_ts->create_font();
	p_ts->font_set_data_ptr(font1, p_font_data, p_font_size);
	Array font = { font1 };
	const int64_t mark_index = p_ts->font_get_glyph_index(font1, 16, p_mark, 0);

	String text = p_prefix + String::chr(p_base);
	for (int j = 0; j < MARKS; j++) {
		text += String::chr(p_mark);
	}
	text += p_suffix;

	RID ctx = p_ts->create_shaped_text();
	TestScopeExit free_rids([&] {
		p_ts->free_rid(ctx);
		p_ts->free_rid(font1);
	});
	REQUIRE_OR_RETURN(ctx != RID(), "Creating text buffer failed.");
	REQUIRE_OR_RETURN(p_ts->shaped_text_add_string(ctx, text, font, 16), "Adding text to the buffer failed.");

	// Walking forward by count steps from head to head to the end; walking back from each grapheme's end finds its head.
	const auto check_walks = [](const Glyph *p_glyphs, int p_size) {
		int pos = 0;
		for (int steps = 0; pos < p_size && steps < p_size; steps++) {
			CHECK_MESSAGE(p_glyphs[pos].count >= 1, "A grapheme head counts no glyphs.");
			if (p_glyphs[pos].count == 0) {
				break;
			}
			pos += p_glyphs[pos].count;
		}
		CHECK_MESSAGE(pos == p_size, "Walking the graphemes forward by count did not reach the end.");
		int end = p_size;
		while (end > 0) {
			int head = end - 1;
			while (head > 0 && p_glyphs[head].count == 0) {
				head--;
			}
			CHECK_MESSAGE(head + p_glyphs[head].count == end, "Walking back did not find the grapheme's head.");
			if (head + p_glyphs[head].count != end) {
				break;
			}
			end = head;
		}
	};

	// The cluster's glyphs are all there, in parts that share no character and together cover the cluster exactly. Every
	// glyph of every part but the first carries GRAPHEME_IS_CLUSTER_PART. A virtual glyph inserted after the cluster (a
	// break or justification space, or a kashida) takes the whole cluster's range, as one after any grapheme takes that
	// grapheme's; any other virtual glyph lies outside it. In logical order (p_logical) those follow all the cluster's
	// glyphs. r_virtual_spaces counts the virtual spaces after the cluster. Returns the number of the cluster's glyphs,
	// and its parts in logical order.
	const auto check_cluster = [&](const Glyph *p_glyphs, int p_size, bool p_logical, LocalVector<ClusterPart> &r_parts, int &r_virtual_spaces) {
		int cluster_glyphs = 0;
		int marks = 0;
		int elongations = 0;
		int last_cluster_glyph = -1;
		int first_cluster_virtual = p_size;
		r_virtual_spaces = 0;
		r_parts.clear();
		for (int j = 0; j < p_size; j++) {
			const int start = p_glyphs[j].start;
			const int end = p_glyphs[j].end;
			if ((p_glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL) {
				if (start == cluster_start && end == cluster_end) {
					const bool space = (p_glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
					r_virtual_spaces += space ? 1 : 0;
					elongations += space ? 0 : 1;
					first_cluster_virtual = MIN(first_cluster_virtual, j);
				} else {
					CHECK_MESSAGE((end <= cluster_start || start >= cluster_end), "A virtual glyph was put inside the cluster.");
				}
				continue;
			}
			if (start < cluster_start || start >= cluster_end) {
				continue;
			}
			cluster_glyphs++;
			last_cluster_glyph = j;
			if (p_glyphs[j].index == mark_index) {
				marks++;
			}
			const bool part_flag = (p_glyphs[j].flags & TextServer::GRAPHEME_IS_CLUSTER_PART) == TextServer::GRAPHEME_IS_CLUSTER_PART;
			CHECK_MESSAGE(part_flag == (start != cluster_start), "GRAPHEME_IS_CLUSTER_PART must mark exactly the glyphs of the parts after the first.");
			if (p_glyphs[j].count > 0) {
				ClusterPart part;
				part.start = start;
				part.end = p_glyphs[j].end;
				part.flags = p_glyphs[j].flags;
				for (int k = j; k < j + p_glyphs[j].count && k < p_size; k++) {
					CHECK_MESSAGE((p_glyphs[k].start == start && p_glyphs[k].end == p_glyphs[j].end), "A glyph's characters differ from its grapheme head's.");
					part.advance += p_glyphs[k].advance * p_glyphs[k].repeat;
				}
				r_parts.push_back(part);
			}
		}
		CHECK_MESSAGE(r_virtual_spaces <= 1, "More than one virtual space was put after the cluster.");
		CHECK_MESSAGE(elongations <= 1, "More than one kashida was put at the cluster.");
		if (p_logical) {
			CHECK_MESSAGE(first_cluster_virtual > last_cluster_glyph, "A virtual glyph sorts among the cluster's glyphs in logical order.");
		}
		CHECK_MESSAGE(marks >= p_min_marks, "Glyphs of the combining marks were dropped.");
		CHECK_MESSAGE(r_parts.size() >= 2, "The long cluster should be split into several parts.");
		r_parts.sort_custom<CompareStart>();
		int expected_start = cluster_start;
		for (const ClusterPart &part : r_parts) {
			CHECK_MESSAGE(part.start == expected_start, "The parts' characters overlap or leave a gap.");
			CHECK_MESSAGE(part.end > part.start, "A part has no characters.");
			expected_start = part.end;
		}
		CHECK_MESSAGE(expected_start == cluster_end, "The parts do not end where the cluster ends.");
		return cluster_glyphs;
	};

	int gl_size = static_cast<int>(p_ts->shaped_text_get_glyph_count(ctx));
	REQUIRE_OR_RETURN(gl_size > 255, "The cluster should shape to more than 255 glyphs.");
	LocalVector<ClusterPart> parts;
	int virtual_spaces = 0;
	check_walks(p_ts->shaped_text_get_glyphs(ctx), gl_size);
	const int cluster_glyphs = check_cluster(p_ts->shaped_text_get_glyphs(ctx), gl_size, false, parts, virtual_spaces);
	CHECK_MESSAGE(cluster_glyphs > 255, "The cluster should hold more than 255 glyphs.");
	REQUIRE_OR_RETURN(parts.size() >= 2, "The cluster was not split.");
	check_walks(p_ts->shaped_text_sort_logical(ctx), gl_size);
	CHECK(check_cluster(p_ts->shaped_text_sort_logical(ctx), gl_size, true, parts, virtual_spaces) == cluster_glyphs);
	const int inner_start = parts[1].start; // Where the second part starts: inside the cluster.
	double cluster_advance = 0.0;
	for (const ClusterPart &part : parts) {
		cluster_advance += part.advance;
	}
	CAPTURE(inner_start);
	CAPTURE(cluster_advance);

	// Carets: shaped_text_get_carets sets t_caret where a grapheme starts and l_caret where one ends. The cluster's edges
	// are its carets, in the line's direction, and a position inside it lies between them.
	const double width = p_ts->shaped_text_get_width(ctx);
	const double start_x = p_ts->shaped_text_get_carets(ctx, cluster_start).t_caret.position.x;
	const double end_x = p_ts->shaped_text_get_carets(ctx, cluster_end).l_caret.position.x;
	const double inner_x = p_ts->shaped_text_get_carets(ctx, inner_start).t_caret.position.x;
	CAPTURE(width);
	CAPTURE(start_x);
	CAPTURE(end_x);
	CAPTURE(inner_x);
	// A soft hyphen and its marks are invisible inside a line, so that cluster has no width and both carets are at one x.
	// Every other cluster has width.
	CHECK((cluster_advance > 0.0) == (p_base != 0x00ad));
	if (p_base == 0x00ad) {
		CHECK(start_x == end_x);
	} else if (p_rtl) {
		CHECK(start_x > end_x);
	} else {
		CHECK(start_x < end_x);
	}
	CHECK(MIN(start_x, end_x) <= inner_x);
	CHECK(inner_x <= MAX(start_x, end_x));
	CHECK(Math::abs(Math::abs(end_x - start_x) - cluster_advance) < 0.01);

	// Grapheme bounds and selection cover the whole cluster, from inside it too.
	const Vector2 bounds = p_ts->shaped_text_get_grapheme_bounds(ctx, inner_start);
	CAPTURE(bounds);
	CHECK(Math::abs((bounds.y - bounds.x) - cluster_advance) < 0.01);
	const Vector<Vector2> selection = p_ts->shaped_text_get_selection(ctx, cluster_start, cluster_end);
	double selected = 0.0;
	for (const Vector2 &range : selection) {
		selected += range.y - range.x;
	}
	CAPTURE(selected);
	CHECK(Math::abs(selected - cluster_advance) < 0.01);

	// Grapheme steps go over the whole cluster, and hit-testing moves one way across the line. As inside any grapheme of
	// more than one character, hit-testing may answer a position inside the cluster: only within the cluster's width, where
	// that position's caret is drawn, and snapping it to a character boundary, as LineEdit and TextEdit do by default,
	// leaves the cluster. Checked again after breaks and justification insert virtual glyphs.
	const auto check_steps_and_hits = [&]() {
		CHECK(p_ts->shaped_text_next_grapheme_pos(ctx, cluster_start) == cluster_end);
		CHECK(p_ts->shaped_text_next_grapheme_pos(ctx, inner_start) == cluster_end);
		CHECK(p_ts->shaped_text_prev_grapheme_pos(ctx, cluster_end) == cluster_start);
		CHECK(p_ts->shaped_text_prev_grapheme_pos(ctx, inner_start) == cluster_start);
		const double line_width = p_ts->shaped_text_get_width(ctx);
		const double edge_a = p_ts->shaped_text_get_carets(ctx, cluster_start).t_caret.position.x;
		const double edge_b = p_ts->shaped_text_get_carets(ctx, cluster_end).l_caret.position.x;
		// From the carets as they are now, not cluster_advance: justification stretches a cluster that is a space.
		const double char_advance = Math::abs(edge_b - edge_a) / (cluster_end - cluster_start);
		int64_t previous = p_rtl ? INT64_MAX : -1;
		for (int step = 0; step <= 200; step++) {
			const double x = line_width * step / 200.0;
			const int64_t pos = p_ts->shaped_text_hit_test_position(ctx, x);
			if (p_rtl) {
				CHECK_MESSAGE(pos <= previous, "Hit-testing moved back across a right-to-left line.");
			} else {
				CHECK_MESSAGE(pos >= previous, "Hit-testing moved back across a left-to-right line.");
			}
			if (pos > cluster_start && pos < cluster_end) {
				CHECK_MESSAGE((x >= MIN(edge_a, edge_b) - 0.01 && x <= MAX(edge_a, edge_b) + 0.01), "Hit-testing gave a position inside the cluster from outside it.");
				const double caret_x = p_ts->shaped_text_get_carets(ctx, pos).t_caret.position.x;
				CHECK_MESSAGE(Math::abs(caret_x - x) <= char_advance / 2.0 + 0.01, "The caret of the hit position is not where the hit was.");
			}
			const int64_t snapped = p_ts->shaped_text_closest_character_pos(ctx, pos);
			CHECK_MESSAGE(!(snapped > cluster_start && snapped < cluster_end), "A hit snapped to a character boundary landed inside the cluster.");
			previous = pos;
		}
	};
	check_steps_and_hits();

	// Overrun trimming to just past the first part keeps or drops the cluster whole: it never cuts before a later part.
	if (!p_rtl) {
		const Glyph *glyphs = p_ts->shaped_text_get_glyphs(ctx);
		double before_second_part = 0.0;
		for (int j = 0; j < gl_size && !(glyphs[j].count > 0 && glyphs[j].start == inner_start); j++) {
			before_second_part += glyphs[j].advance * glyphs[j].repeat;
		}
		p_ts->shaped_text_overrun_trim_to_width(ctx, before_second_part + 0.25, TextServer::OVERRUN_TRIM);
		const int64_t trim_pos = p_ts->shaped_text_get_trim_pos(ctx);
		CAPTURE(trim_pos);
		if (trim_pos >= 0 && trim_pos < gl_size) {
			CHECK_FALSE(glyph_continues_cluster(p_ts->shaped_text_get_glyphs(ctx), static_cast<int>(trim_pos)));
		}
		p_ts->shaped_text_overrun_trim_to_width(ctx, 0.0, TextServer::OVERRUN_NO_TRIM);
	}

	// Breaks: update_breaks inserts at most one virtual space after the cluster (more fails it with "Invalid break insert
	// count!"). A space or soft hyphen cluster takes its flags from its first character in every part, and a soft break,
	// not a virtual space, after its last part.
	CHECK(p_ts->shaped_text_update_breaks(ctx));
	gl_size = static_cast<int>(p_ts->shaped_text_get_glyph_count(ctx));
	check_walks(p_ts->shaped_text_get_glyphs(ctx), gl_size);
	CHECK(check_cluster(p_ts->shaped_text_sort_logical(ctx), gl_size, true, parts, virtual_spaces) == cluster_glyphs);
	if (is_whitespace(p_base) || p_base == 0x00ad) {
		const int class_flag = p_base == 0x00ad ? TextServer::GRAPHEME_IS_SOFT_HYPHEN : TextServer::GRAPHEME_IS_SPACE;
		for (const ClusterPart &part : parts) {
			CHECK_MESSAGE((part.flags & class_flag) == class_flag, "A part did not take its flags from the cluster's first character.");
		}
		CHECK_MESSAGE((parts[parts.size() - 1].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT, "The cluster's last part should be a soft break.");
		CHECK_MESSAGE(virtual_spaces == 0, "A virtual space was inserted after a space or soft hyphen.");
	}
	check_steps_and_hits();

	// A line that ends with a soft hyphen's cluster draws one hyphen, in place of its first part's head, not of every
	// part's head or among its marks.
	if (p_base == 0x00ad) {
		const int64_t hyphen_index = p_ts->font_get_glyph_index(font1, 16, 0x00ad, 0);
		CHECK(hyphen_index != 0);
		const RID line = p_ts->shaped_text_substr(ctx, 0, cluster_end);
		TestScopeExit free_line([&] { p_ts->free_rid(line); });
		REQUIRE_OR_RETURN(line != RID(), "The line could not be cut from the text.");
		const Glyph *line_glyphs = p_ts->shaped_text_get_glyphs(line);
		const int line_size = static_cast<int>(p_ts->shaped_text_get_glyph_count(line));
		int hyphens = 0;
		int hyphens_on_first_head = 0;
		for (int j = 0; j < line_size; j++) {
			if (line_glyphs[j].start >= cluster_start && line_glyphs[j].index == hyphen_index) {
				hyphens++;
				const bool part = (line_glyphs[j].flags & TextServer::GRAPHEME_IS_CLUSTER_PART) == TextServer::GRAPHEME_IS_CLUSTER_PART;
				hyphens_on_first_head += (line_glyphs[j].count > 0 && !part) ? 1 : 0;
			}
		}
		CAPTURE(hyphens);
		CHECK(hyphens == 1);
		CHECK(hyphens_on_first_head == 1);
	}

	// Neither word, grapheme nor adaptive line breaking breaks inside the cluster or makes an empty line, and word breaks
	// fall outside it.
	const BitField<TextServer::LineBreakFlag> flag_sets[] = {
		TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND,
		TextServer::BREAK_MANDATORY | TextServer::BREAK_GRAPHEME_BOUND,
		TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_GRAPHEME_BOUND | TextServer::BREAK_ADAPTIVE,
	};
	for (const BitField<TextServer::LineBreakFlag> &flags : flag_sets) {
		const PackedInt32Array lines = p_ts->shaped_text_get_line_breaks(ctx, 1.0, 0, flags);
		CHECK_MESSAGE(lines.size() >= 4, "The narrow width should wrap the text.");
		for (int j = 0; j < lines.size(); j++) {
			CHECK_MESSAGE(!(lines[j] > cluster_start && lines[j] < cluster_end), "A line was broken inside the cluster.");
		}
		for (int j = 0; j + 1 < lines.size(); j += 2) {
			CHECK_MESSAGE(lines[j] < lines[j + 1], "Line breaking made an empty line.");
		}
		// Breaking at grapheme bounds alone may break right after the cluster, and at this width does where no space follows
		// it to hang at the line's end.
		if (flags.has_flag(TextServer::BREAK_GRAPHEME_BOUND) && !flags.has_flag(TextServer::BREAK_WORD_BOUND) && cluster_end < text.length() && !is_whitespace(text[cluster_end])) {
			CHECK_MESSAGE(lines.has(cluster_end), "No line was broken right after the cluster.");
		}
	}
	const PackedInt32Array words = p_ts->shaped_text_get_word_breaks(ctx);
	for (int j = 0; j < words.size(); j++) {
		CHECK_MESSAGE(!(words[j] > cluster_start && words[j] < cluster_end), "A word boundary fell inside the cluster.");
	}

	// Justification, with a word boundary at the cluster's start, inserts nothing into the cluster, and widens a space
	// cluster once.
	p_ts->shaped_text_fit_to_width(ctx, width * 2.0, TextServer::JUSTIFICATION_WORD_BOUND | TextServer::JUSTIFICATION_KASHIDA);
	gl_size = static_cast<int>(p_ts->shaped_text_get_glyph_count(ctx));
	check_walks(p_ts->shaped_text_get_glyphs(ctx), gl_size);
	CHECK(check_cluster(p_ts->shaped_text_get_glyphs(ctx), gl_size, false, parts, virtual_spaces) == cluster_glyphs);
	check_walks(p_ts->shaped_text_sort_logical(ctx), gl_size);
	CHECK(check_cluster(p_ts->shaped_text_sort_logical(ctx), gl_size, true, parts, virtual_spaces) == cluster_glyphs);
	check_steps_and_hits();
}

// A text server whose only shaped text is a glyph array the test builds: "a", one character shaped into 300 glyphs,
// "b". No bundled font shapes one character into more than 255 glyphs, so this builds the split TextServerAdvanced
// makes for one: a part of 255 glyphs and a part of 45, both keeping the cluster's one character [1, 2), the second
// carrying GRAPHEME_IS_CLUSTER_PART. Every glyph is 1 wide, "a" and "b" 10. It checks the base TextServer's grapheme
// walks.
class SplitClusterTextServer : public TextServerExtension {
public:
	LocalVector<Glyph> glyphs; // Buffer (visual) order.
	LocalVector<Glyph> logical;

	SplitClusterTextServer(bool p_rtl) {
		const uint16_t rtl = p_rtl ? static_cast<uint16_t>(TextServer::GRAPHEME_IS_RTL) : static_cast<uint16_t>(0);
		const auto grapheme = [&](int p_start, int p_count, float p_advance, int p_flags) {
			LocalVector<Glyph> part;
			for (int j = 0; j < p_count; j++) {
				Glyph gl;
				gl.start = p_start;
				gl.end = p_start + 1;
				gl.advance = p_advance;
				gl.index = 1;
				gl.flags = static_cast<uint16_t>(p_flags & TextServer::GRAPHEME_IS_CLUSTER_PART);
				if (j == 0) {
					gl.count = static_cast<uint8_t>(p_count);
					gl.flags = static_cast<uint16_t>(p_flags | TextServer::GRAPHEME_IS_VALID | rtl);
				}
				part.push_back(gl);
			}
			return part;
		};
		const LocalVector<Glyph> a = grapheme(0, 1, 10.0f, 0);
		const LocalVector<Glyph> first = grapheme(1, 255, 1.0f, 0);
		const LocalVector<Glyph> second = grapheme(1, 45, 1.0f, TextServer::GRAPHEME_IS_CLUSTER_PART);
		const LocalVector<Glyph> b = grapheme(2, 1, 10.0f, 0);
		for (const LocalVector<Glyph> *part : { &a, &first, &second, &b }) {
			for (const Glyph &gl : *part) {
				logical.push_back(gl);
			}
		}
		// A right-to-left run reverses the graphemes and the parts in the buffer.
		const LocalVector<const LocalVector<Glyph> *> order = p_rtl ? LocalVector<const LocalVector<Glyph> *>({ &b, &second, &first, &a }) : LocalVector<const LocalVector<Glyph> *>({ &a, &first, &second, &b });
		for (const LocalVector<Glyph> *part : order) {
			for (const Glyph &gl : *part) {
				glyphs.push_back(gl);
			}
		}
	}

	virtual Orientation shaped_text_get_orientation(const RID &) const override { return ORIENTATION_HORIZONTAL; }
	virtual Vector2i shaped_text_get_range(const RID &) const override { return Vector2i(0, 3); }
	virtual double shaped_text_get_ascent(const RID &) const override { return 10.0; }
	virtual double shaped_text_get_descent(const RID &) const override { return 2.0; }
	virtual double shaped_text_get_width(const RID &) const override { return 320.0; }
	virtual int64_t shaped_text_get_glyph_count(const RID &) const override { return glyphs.size(); }
	virtual const Glyph *shaped_text_get_glyphs(const RID &) const override { return glyphs.ptr(); }
	virtual const Glyph *shaped_text_sort_logical(const RID &) override { return logical.ptr(); }
	virtual bool shaped_text_update_breaks(const RID &) override { return true; }
	virtual bool shaped_text_update_justification_ops(const RID &) override { return true; }
};

TEST_CASE("[TextServer] A one-character cluster split into parts is one grapheme to carets, hit testing, bounds and breaks") {
	for (const bool rtl : { false, true }) {
		CAPTURE(rtl);
		Ref<SplitClusterTextServer> ts = memnew(SplitClusterTextServer(rtl));
		const RID shaped;
		const int size = static_cast<int>(ts->glyphs.size());

		// The parts' glyphs lie at x = 10 to 310 in the buffer in both directions; "a" is left of them left to right.
		const CaretInfo at_start = ts->shaped_text_get_carets(shaped, 1);
		const CaretInfo at_end = ts->shaped_text_get_carets(shaped, 2);
		const real_t start_x = at_start.t_caret.position.x;
		const real_t start_width = at_start.t_caret.size.x;
		const real_t end_x = at_end.l_caret.position.x;
		CAPTURE(start_x);
		CAPTURE(start_width);
		CAPTURE(end_x);
		CHECK(start_x == (rtl ? real_t(310.0) : real_t(10.0)));
		CHECK(Math::abs(start_width) == real_t(300.0));
		CHECK(end_x == (rtl ? real_t(10.0) : real_t(310.0)));

		// Bounds go to the first grapheme in the buffer whose range holds the position, its end included: pick the position
		// past "a" left to right and before "b" right to left.
		const Vector2 bounds = ts->shaped_text_get_grapheme_bounds(shaped, rtl ? 1 : 2);
		CAPTURE(bounds);
		CHECK(bounds == Vector2(10, 310));
		const Vector<Vector2> selection = ts->shaped_text_get_selection(shaped, 1, 2);
		real_t selected = 0.0;
		for (const Vector2 &range : selection) {
			selected += range.y - range.x;
		}
		CHECK(selected == real_t(300.0));
		CHECK(ts->shaped_text_next_grapheme_pos(shaped, 1) == 2);
		CHECK(ts->shaped_text_prev_grapheme_pos(shaped, 2) == 1);

		// x = 280 is in the cluster's right half, but the left half of its 45-glyph part.
		CHECK(ts->shaped_text_hit_test_position(shaped, 280.0) == (rtl ? 1 : 2));
		CHECK(ts->shaped_text_hit_test_position(shaped, 40.0) == (rtl ? 2 : 1));

		// Breaking at every grapheme gives "a", the cluster and "b": none between the parts, none empty.
		const PackedInt32Array lines = ts->shaped_text_get_line_breaks(shaped, 100.0, 0, TextServer::BREAK_MANDATORY | TextServer::BREAK_GRAPHEME_BOUND);
		CAPTURE(lines);
		CHECK(lines == PackedInt32Array({ 0, 1, 1, 2, 2, 3 }));

		// RichTextLabel moves a part with the glyph before it when glyph_continues_cluster holds: for the buffer's later
		// part only (the 255-glyph part right to left, the 45-glyph part left to right).
		int heads_continuing = 0;
		for (int j = 0; j < size; j++) {
			if (ts->glyphs[j].count > 0 && glyph_continues_cluster(ts->glyphs.ptr(), j)) {
				heads_continuing++;
				CHECK(j == (rtl ? 1 + 45 : 1 + 255));
			}
		}
		CHECK(heads_continuing == 1);

		// Right to left with nothing after the cluster in the buffer: the hit at the line's right edge is the cluster's first
		// character, although the last glyph is not a grapheme head and so does not say it is right to left.
		if (rtl) {
			ts->glyphs.resize(size - 1); // Drop "a".
			CHECK(ts->shaped_text_hit_test_position(shaped, 320.0) == 1);
		}
	}
}

TEST_SUITE("[TextServer]") {
	TEST_CASE("[TextServer] Init, font loading and shaping") {
		SUBCASE("[TextServer] Loading fonts") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC)) {
					continue;
				}

				RID font = ts->create_font();
				ts->font_set_data_ptr(font, _font_Inter_Regular, _font_Inter_Regular_size);
				CHECK_FALSE_MESSAGE(font == RID(), "Loading font failed.");
				ts->free_rid(font);
			}
		}

		SUBCASE("[TextServer] Text layout: Font fallback") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);
				ts->font_set_allow_system_fallback(font1, false);
				RID font2 = ts->create_font();
				ts->font_set_data_ptr(font2, _font_NotoSansThai_Regular, _font_NotoSansThai_Regular_size);
				ts->font_set_allow_system_fallback(font2, false);

				Array font = { font1, font2 };
				String test = U"คนอ้วน khon uan ראה";
				//                 6^       17^

				RID ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

				const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
				int gl_size = ts->shaped_text_get_glyph_count(ctx);
				CHECK_FALSE_MESSAGE(gl_size == 0, "Shaping failed");
				for (int j = 0; j < gl_size; j++) {
					if (glyphs[j].start < 6) {
						CHECK_FALSE_MESSAGE(glyphs[j].font_rid != font[1], "Incorrect font selected.");
					}
					if ((glyphs[j].start > 6) && (glyphs[j].start < 16)) {
						CHECK_FALSE_MESSAGE(glyphs[j].font_rid != font[0], "Incorrect font selected.");
					}
					if (glyphs[j].start > 16 && glyphs[j].start < test.length()) { // The range is checked below; do not read past the string.
						CHECK_FALSE_MESSAGE(glyphs[j].font_rid != RID(), "Incorrect font selected.");
						CHECK_FALSE_MESSAGE(glyphs[j].index != test[glyphs[j].start], "Incorrect glyph index.");
					}
					CHECK_FALSE_MESSAGE((glyphs[j].start < 0 || glyphs[j].end > test.length()), "Incorrect glyph range.");
					CHECK_FALSE_MESSAGE(glyphs[j].font_size != 16, "Incorrect glyph font size.");
				}

				ts->free_rid(ctx);

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}

		SUBCASE("[TextServer] Text layout: BiDi") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_BIDI_LAYOUT)) {
					continue;
				}

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);
				RID font2 = ts->create_font();
				ts->font_set_data_ptr(font2, _font_Vazirmatn_Regular, _font_Vazirmatn_Regular_size);

				Array font = { font1, font2 };
				String test = U"Arabic (اَلْعَرَبِيَّةُ, al-ʿarabiyyah)";
				//                    7^      26^

				RID ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

				const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
				int gl_size = ts->shaped_text_get_glyph_count(ctx);
				CHECK_FALSE_MESSAGE(gl_size == 0, "Shaping failed");
				for (int j = 0; j < gl_size; j++) {
					if (glyphs[j].count > 0) {
						if (glyphs[j].start < 7) {
							CHECK_FALSE_MESSAGE(((glyphs[j].flags & TextServer::GRAPHEME_IS_RTL) == TextServer::GRAPHEME_IS_RTL), "Incorrect direction.");
						}
						if ((glyphs[j].start > 8) && (glyphs[j].start < 23)) {
							CHECK_FALSE_MESSAGE(((glyphs[j].flags & TextServer::GRAPHEME_IS_RTL) != TextServer::GRAPHEME_IS_RTL), "Incorrect direction.");
						}
						if (glyphs[j].start > 26) {
							CHECK_FALSE_MESSAGE(((glyphs[j].flags & TextServer::GRAPHEME_IS_RTL) == TextServer::GRAPHEME_IS_RTL), "Incorrect direction.");
						}
					}
				}

				ts->free_rid(ctx);

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}

		SUBCASE("[TextServer] Text layout: Line break and align points") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);
				ts->font_set_allow_system_fallback(font1, false);
				RID font2 = ts->create_font();
				ts->font_set_data_ptr(font2, _font_NotoSansThai_Regular, _font_NotoSansThai_Regular_size);
				ts->font_set_allow_system_fallback(font2, false);
				RID font3 = ts->create_font();
				ts->font_set_data_ptr(font3, _font_Vazirmatn_Regular, _font_Vazirmatn_Regular_size);
				ts->font_set_allow_system_fallback(font3, false);

				Array font = { font1, font2, font3 };
				{
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					ts->shaped_text_add_string(ctx, U"Xtest", font, 10);
					ts->shaped_text_add_string(ctx, U"xs", font, 10);
					RID sctx = ts->shaped_text_substr(ctx, 1, 5);
					CHECK_FALSE_MESSAGE(sctx == RID(), "Creating substring text buffer failed.");
					PackedInt32Array sbrk = ts->shaped_text_get_character_breaks(sctx);
					CHECK_FALSE_MESSAGE(sbrk.size() != 5, "Invalid substring char breaks number.");
					if (sbrk.size() == 5) {
						CHECK_FALSE_MESSAGE(sbrk[0] != 2, "Invalid substring char break position.");
						CHECK_FALSE_MESSAGE(sbrk[1] != 3, "Invalid substring char break position.");
						CHECK_FALSE_MESSAGE(sbrk[2] != 4, "Invalid substring char break position.");
						CHECK_FALSE_MESSAGE(sbrk[3] != 5, "Invalid substring char break position.");
						CHECK_FALSE_MESSAGE(sbrk[4] != 6, "Invalid substring char break position.");
					}
					PackedInt32Array fbrk = ts->shaped_text_get_character_breaks(ctx);
					CHECK_FALSE_MESSAGE(fbrk.size() != 7, "Invalid char breaks number.");
					if (fbrk.size() == 7) {
						CHECK_FALSE_MESSAGE(fbrk[0] != 1, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[1] != 2, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[2] != 3, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[3] != 4, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[4] != 5, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[5] != 6, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[6] != 7, "Invalid char break position.");
					}
					PackedInt32Array rbrk = ts->string_get_character_breaks(U"Xtestxs");
					CHECK_FALSE_MESSAGE(rbrk.size() != 7, "Invalid char breaks number.");
					if (rbrk.size() == 7) {
						CHECK_FALSE_MESSAGE(rbrk[0] != 1, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[1] != 2, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[2] != 3, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[3] != 4, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[4] != 5, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[5] != 6, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[6] != 7, "Invalid char break position.");
					}

					ts->free_rid(sctx);
					ts->free_rid(ctx);
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) {
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					ts->shaped_text_add_string(ctx, U"X❤️‍🔥", font, 10);
					ts->shaped_text_add_string(ctx, U"xs", font, 10);
					RID sctx = ts->shaped_text_substr(ctx, 1, 5);
					CHECK_FALSE_MESSAGE(sctx == RID(), "Creating substring text buffer failed.");
					PackedInt32Array sbrk = ts->shaped_text_get_character_breaks(sctx);
					CHECK_FALSE_MESSAGE(sbrk.size() != 2, "Invalid substring char breaks number.");
					if (sbrk.size() == 2) {
						CHECK_FALSE_MESSAGE(sbrk[0] != 5, "Invalid substring char break position.");
						CHECK_FALSE_MESSAGE(sbrk[1] != 6, "Invalid substring char break position.");
					}
					PackedInt32Array fbrk = ts->shaped_text_get_character_breaks(ctx);
					CHECK_FALSE_MESSAGE(fbrk.size() != 4, "Invalid char breaks number.");
					if (fbrk.size() == 4) {
						CHECK_FALSE_MESSAGE(fbrk[0] != 1, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[1] != 5, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[2] != 6, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(fbrk[3] != 7, "Invalid char break position.");
					}
					PackedInt32Array rbrk = ts->string_get_character_breaks(U"X❤️‍🔥xs");
					CHECK_FALSE_MESSAGE(rbrk.size() != 4, "Invalid char breaks number.");
					if (rbrk.size() == 4) {
						CHECK_FALSE_MESSAGE(rbrk[0] != 1, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[1] != 5, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[2] != 6, "Invalid char break position.");
						CHECK_FALSE_MESSAGE(rbrk[3] != 7, "Invalid char break position.");
					}

					ts->free_rid(sctx);
					ts->free_rid(ctx);
				}

				{
					String test = U"Test test long text long text\n";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);
					ts->shaped_text_update_justification_ops(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);

					CHECK_FALSE_MESSAGE(gl_size != 30, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						if (j == 4 || j == 9 || j == 14 || j == 19 || j == 24) {
							CHECK_FALSE_MESSAGE((!soft || !space || hard || virt || elo), "Invalid glyph flags.");
						} else if (j == 29) {
							CHECK_FALSE_MESSAGE((soft || !space || !hard || virt || elo), "Invalid glyph flags.");
						} else {
							CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
						}
					}
					ts->free_rid(ctx);
				}

				{
					String test = U"الحمـد";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);
					CHECK_FALSE_MESSAGE(gl_size != 6, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
					}
					if (ts->has_feature(TextServer::FEATURE_KASHIDA_JUSTIFICATION)) {
						ts->shaped_text_update_justification_ops(ctx);

						glyphs = ts->shaped_text_get_glyphs(ctx);
						gl_size = ts->shaped_text_get_glyph_count(ctx);

						CHECK_FALSE_MESSAGE(gl_size != 6, "Invalid glyph count.");
						for (int j = 0; j < gl_size; j++) {
							bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
							bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
							bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
							bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
							bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
							if (j == 1) {
								CHECK_FALSE_MESSAGE((soft || space || hard || virt || !elo), "Invalid glyph flags.");
							} else {
								CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
							}
						}
					}
					ts->free_rid(ctx);
				}

				{
					String test = U"الحمد";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);
					CHECK_FALSE_MESSAGE(gl_size != 5, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
					}

					if (ts->has_feature(TextServer::FEATURE_KASHIDA_JUSTIFICATION)) {
						ts->shaped_text_update_justification_ops(ctx);

						glyphs = ts->shaped_text_get_glyphs(ctx);
						gl_size = ts->shaped_text_get_glyph_count(ctx);

						CHECK_FALSE_MESSAGE(gl_size != 6, "Invalid glyph count.");
						for (int j = 0; j < gl_size; j++) {
							bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
							bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
							bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
							bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
							bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
							if (j == 1) {
								CHECK_FALSE_MESSAGE((soft || space || hard || !virt || !elo), "Invalid glyph flags.");
							} else {
								CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
							}
						}
					}
					ts->free_rid(ctx);
				}

				{
					String test = U"الحمـد الرياضي العربي";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);

					CHECK_FALSE_MESSAGE(gl_size != 21, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						if (j == 6 || j == 14) {
							CHECK_FALSE_MESSAGE((!soft || !space || hard || virt || elo), "Invalid glyph flags.");
						} else {
							CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
						}
					}

					if (ts->has_feature(TextServer::FEATURE_KASHIDA_JUSTIFICATION)) {
						ts->shaped_text_update_justification_ops(ctx);

						glyphs = ts->shaped_text_get_glyphs(ctx);
						gl_size = ts->shaped_text_get_glyph_count(ctx);

						CHECK_FALSE_MESSAGE(gl_size != 23, "Invalid glyph count.");
						for (int j = 0; j < gl_size; j++) {
							bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
							bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
							bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
							bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
							bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
							if (j == 7 || j == 16) {
								CHECK_FALSE_MESSAGE((!soft || !space || hard || virt || elo), "Invalid glyph flags.");
							} else if (j == 3 || j == 9) {
								CHECK_FALSE_MESSAGE((soft || space || hard || !virt || !elo), "Invalid glyph flags.");
							} else if (j == 18) {
								CHECK_FALSE_MESSAGE((soft || space || hard || virt || !elo), "Invalid glyph flags.");
							} else {
								CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
							}
						}
					}

					ts->free_rid(ctx);
				}

				{
					String test = U"เป็น ภาษา ราชการ และ ภาษา";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);
					ts->shaped_text_update_justification_ops(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);

					CHECK_FALSE_MESSAGE(gl_size != 25, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						if (j == 4 || j == 9 || j == 16 || j == 20) {
							CHECK_FALSE_MESSAGE((!soft || !space || hard || virt || elo), "Invalid glyph flags.");
						} else {
							CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
						}
					}
					ts->free_rid(ctx);
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) { // Line breaking opportunities.
					String test = U"เป็นภาษาราชการและภาษา";
					RID ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					bool ok = ts->shaped_text_add_string(ctx, test, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
					ts->shaped_text_update_breaks(ctx);
					ts->shaped_text_update_justification_ops(ctx);

					const Glyph *glyphs = ts->shaped_text_get_glyphs(ctx);
					int gl_size = ts->shaped_text_get_glyph_count(ctx);

					CHECK_FALSE_MESSAGE(gl_size != 25, "Invalid glyph count.");
					for (int j = 0; j < gl_size; j++) {
						bool hard = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_HARD) == TextServer::GRAPHEME_IS_BREAK_HARD;
						bool soft = (glyphs[j].flags & TextServer::GRAPHEME_IS_BREAK_SOFT) == TextServer::GRAPHEME_IS_BREAK_SOFT;
						bool space = (glyphs[j].flags & TextServer::GRAPHEME_IS_SPACE) == TextServer::GRAPHEME_IS_SPACE;
						bool virt = (glyphs[j].flags & TextServer::GRAPHEME_IS_VIRTUAL) == TextServer::GRAPHEME_IS_VIRTUAL;
						bool elo = (glyphs[j].flags & TextServer::GRAPHEME_IS_ELONGATION) == TextServer::GRAPHEME_IS_ELONGATION;
						if (j == 4 || j == 9 || j == 16 || j == 20) {
							CHECK_FALSE_MESSAGE((!soft || !space || hard || !virt || elo), "Invalid glyph flags.");
						} else {
							CHECK_FALSE_MESSAGE((soft || space || hard || virt || elo), "Invalid glyph flags.");
						}
					}
					ts->free_rid(ctx);
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) { // Break line.
					struct TestCase {
						String text;
						PackedInt32Array breaks;
					};
					TestCase cases[] = {
						{ U"            เมาส์ตัวนี้", { 0, 17, 17, 23 } },
						{ U"              กู้ไฟล์", { 0, 17, 17, 21 } },
						{ U"             ไม่มีคำ", { 0, 18, 18, 20 } },
						{ U"             ไม่มีคำพูด", { 0, 18, 18, 23 } },
						{ U"            ไม่มีคำ", { 0, 17, 17, 19 } },
						{ U"         มีอุปกรณ์\nนี้", { 0, 11, 11, 19, 19, 22 } },
						{ U"الحمدا لحمدا لحمـــد", { 0, 13, 13, 20 } },
						{ U"         الحمد test", { 0, 15, 15, 19 } },
						{ U"الحمـد الرياضي العربي", { 0, 7, 7, 15, 15, 21 } },
						{ U"test \rtest", { 0, 6, 6, 10 } },
						{ U"test\r test", { 0, 5, 5, 10 } },
						{ U"test\r test \r test", { 0, 5, 5, 12, 12, 17 } },
					};
					for (size_t j = 0; j < std_size(cases); j++) {
						RID ctx = ts->create_shaped_text();
						CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
						bool ok = ts->shaped_text_add_string(ctx, cases[j].text, font, 16);
						CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

						PackedInt32Array breaks = ts->shaped_text_get_line_breaks(ctx, 90.0);
						CHECK_FALSE_MESSAGE(breaks != cases[j].breaks, "Invalid break points.");

						breaks = ts->shaped_text_get_line_breaks_adv(ctx, { 90.0 }, 0, false);
						CHECK_FALSE_MESSAGE(breaks != cases[j].breaks, "Invalid break points.");

						ts->free_rid(ctx);
					}
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) { // Break line and trim spaces.
					struct TestCase {
						String text;
						PackedInt32Array breaks;
						BitField<TextServer::LineBreakFlag> flags = TextServer::BREAK_NONE;
					};
					TestCase cases[] = {
						{ U"test \rtest", { 0, 4, 6, 10 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES },
						{ U"test \rtest", { 0, 6, 6, 10 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_START_EDGE_SPACES },
						{ U"test\r test", { 0, 4, 6, 10 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES },
						{ U"test\r test", { 0, 4, 5, 10 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_END_EDGE_SPACES },
						{ U"test\r test \r test", { 0, 4, 6, 10, 13, 17 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES },
						{ U"test\r test \r test", { 0, 5, 6, 12, 13, 17 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_START_EDGE_SPACES },
						{ U"test\r test \r test", { 0, 4, 5, 10, 12, 17 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND | TextServer::BREAK_TRIM_END_EDGE_SPACES },
						{ U"test\r test \r test", { 0, 5, 5, 12, 12, 17 }, TextServer::BREAK_MANDATORY | TextServer::BREAK_WORD_BOUND },
					};
					for (size_t j = 0; j < sizeof(cases) / sizeof(TestCase); j++) {
						RID ctx = ts->create_shaped_text();
						CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
						bool ok = ts->shaped_text_add_string(ctx, cases[j].text, font, 16);
						CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

						PackedInt32Array breaks = ts->shaped_text_get_line_breaks(ctx, 90.0, 0, cases[j].flags);
						CHECK_FALSE_MESSAGE(breaks != cases[j].breaks, "Invalid break points.");

						breaks = ts->shaped_text_get_line_breaks_adv(ctx, { 90.0 }, 0, false, cases[j].flags);
						CHECK_FALSE_MESSAGE(breaks != cases[j].breaks, "Invalid break points.");

						ts->free_rid(ctx);
					}
				}

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}

		SUBCASE("[TextServer] Text layout: Line breaking") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				String test_1 = U"test test test";
				//                   5^  10^

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);
				RID font2 = ts->create_font();
				ts->font_set_data_ptr(font2, _font_NotoSansThai_Regular, _font_NotoSansThai_Regular_size);

				Array font = { font1, font2 };
				RID ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				bool ok = ts->shaped_text_add_string(ctx, test_1, font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

				PackedInt32Array brks = ts->shaped_text_get_line_breaks(ctx, 1);
				CHECK_FALSE_MESSAGE(brks.size() != 6, "Invalid line breaks number.");
				if (brks.size() == 6) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 5, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 10, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[4] != 10, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[5] != 14, "Invalid line break position.");
				}

				brks = ts->shaped_text_get_line_breaks(ctx, 35.0, 0, TextServer::BREAK_WORD_BOUND | TextServer::BREAK_MANDATORY | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES);
				CHECK_FALSE_MESSAGE(brks.size() != 6, "Invalid line breaks number.");
				if (brks.size() == 6) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 4, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 9, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[4] != 10, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[5] != 14, "Invalid line break position.");
				}

				ts->free_rid(ctx);

				String test_2 = U"Word Wrap";
				//                   5^

				ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				ok = ts->shaped_text_add_string(ctx, test_2, font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

				brks = ts->shaped_text_get_line_breaks(ctx, 43);
				CHECK_FALSE_MESSAGE(brks.size() != 4, "Invalid line breaks number.");
				if (brks.size() == 4) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 5, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 9, "Invalid line break position.");
				}

				brks = ts->shaped_text_get_line_breaks(ctx, 43.0, 0, TextServer::BREAK_WORD_BOUND | TextServer::BREAK_MANDATORY | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES);
				CHECK_FALSE_MESSAGE(brks.size() != 4, "Invalid line breaks number.");
				if (brks.size() == 4) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 4, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 9, "Invalid line break position.");
				}

				brks = ts->shaped_text_get_line_breaks(ctx, 43.0, 0, TextServer::BREAK_WORD_BOUND | TextServer::BREAK_ADAPTIVE | TextServer::BREAK_MANDATORY | TextServer::BREAK_TRIM_START_EDGE_SPACES | TextServer::BREAK_TRIM_END_EDGE_SPACES);
				CHECK_FALSE_MESSAGE(brks.size() != 4, "Invalid line breaks number.");
				if (brks.size() == 4) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 4, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 9, "Invalid line break position.");
				}

				brks = ts->shaped_text_get_line_breaks(ctx, 43.0, 0, TextServer::BREAK_WORD_BOUND | TextServer::BREAK_ADAPTIVE | TextServer::BREAK_MANDATORY);
				CHECK_FALSE_MESSAGE(brks.size() != 6, "Invalid line breaks number.");
				if (brks.size() == 6) {
					CHECK_FALSE_MESSAGE(brks[0] != 0, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[1] != 4, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[2] != 4, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[3] != 5, "Invalid line break position.");

					CHECK_FALSE_MESSAGE(brks[4] != 5, "Invalid line break position.");
					CHECK_FALSE_MESSAGE(brks[5] != 9, "Invalid line break position.");
				}

				ts->free_rid(ctx);

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}

		SUBCASE("[TextServer] Text layout: Justification") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);
				RID font2 = ts->create_font();
				ts->font_set_data_ptr(font2, _font_Vazirmatn_Regular, _font_Vazirmatn_Regular_size);

				Array font = { font1, font2 };
				String test_1 = U"الحمد";
				String test_2 = U"الحمد test";
				String test_3 = U"test test";
				//                    7^      26^

				RID ctx;
				bool ok;
				float width_old, width;
				if (ts->has_feature(TextServer::FEATURE_KASHIDA_JUSTIFICATION)) {
					ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					ok = ts->shaped_text_add_string(ctx, test_1, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

					width_old = ts->shaped_text_get_width(ctx);
					width = ts->shaped_text_fit_to_width(ctx, 100, TextServer::JUSTIFICATION_WORD_BOUND);
					CHECK_FALSE_MESSAGE((width != width_old), "Invalid fill width.");
					width = ts->shaped_text_fit_to_width(ctx, 100, TextServer::JUSTIFICATION_WORD_BOUND | TextServer::JUSTIFICATION_KASHIDA);
					CHECK_FALSE_MESSAGE((width <= width_old || width > 100), "Invalid fill width.");

					ts->free_rid(ctx);

					ctx = ts->create_shaped_text();
					CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
					ok = ts->shaped_text_add_string(ctx, test_2, font, 16);
					CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

					width_old = ts->shaped_text_get_width(ctx);
					width = ts->shaped_text_fit_to_width(ctx, 100, TextServer::JUSTIFICATION_WORD_BOUND);
					CHECK_FALSE_MESSAGE((width <= width_old || width > 100), "Invalid fill width.");
					width = ts->shaped_text_fit_to_width(ctx, 100, TextServer::JUSTIFICATION_WORD_BOUND | TextServer::JUSTIFICATION_KASHIDA);
					CHECK_FALSE_MESSAGE((width <= width_old || width > 100), "Invalid fill width.");

					ts->free_rid(ctx);
				}

				ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				ok = ts->shaped_text_add_string(ctx, test_3, font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");

				width_old = ts->shaped_text_get_width(ctx);
				width = ts->shaped_text_fit_to_width(ctx, 100, TextServer::JUSTIFICATION_WORD_BOUND);
				CHECK_FALSE_MESSAGE((width <= width_old || width > 100), "Invalid fill width.");

				ts->free_rid(ctx);

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}

		SUBCASE("[TextServer] Unicode identifiers") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				static const char32_t *data[19] = { U"-30", U"100", U"10.1", U"10,1", U"1e2", U"1e-2", U"1e2e3", U"0xAB", U"AB", U"Test1", U"1Test", U"Test*1", U"test_testeT", U"test_tes teT", U"عَلَيْكُمْ", U"عَلَيْكُمْTest", U"ӒӖӚӜ", U"_test", U"ÂÃÄÅĀĂĄÇĆĈĊ" };
				static bool isid[19] = { false, false, false, false, false, false, false, false, true, true, false, false, true, false, true, true, true, true, true };
				for (int j = 0; j < 19; j++) {
					String s = String(data[j]);
					CHECK(ts->is_valid_identifier(s) == isid[j]);
				}

				if (ts->has_feature(TextServer::FEATURE_UNICODE_IDENTIFIERS)) {
					// Test UAX 3.2 ZW(N)J usage.
					CHECK(ts->is_valid_identifier(U"\u0646\u0627\u0645\u0647\u200C\u0627\u06CC"));
					CHECK(ts->is_valid_identifier(U"\u0D26\u0D43\u0D15\u0D4D\u200C\u0D38\u0D3E\u0D15\u0D4D\u0D37\u0D3F"));
					CHECK(ts->is_valid_identifier(U"\u0DC1\u0DCA\u200D\u0DBB\u0DD3"));
				}
			}
		}

		SUBCASE("[TextServer] Unicode letters") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				struct ul_testcase {
					int fail_index = -1; // Expecting failure at given index.
					char32_t text[10]; // Using 0 as the terminator.
				};
				ul_testcase cases[14] = {
					{
							0,
							{ 0x2D, 0x33, 0x30, 0, 0, 0, 0, 0, 0, 0 }, // "-30"
					},
					{
							1,
							{ 0x61, 0x2E, 0x31, 0, 0, 0, 0, 0, 0, 0 }, // "a.1"
					},
					{
							1,
							{ 0x61, 0x2C, 0x31, 0, 0, 0, 0, 0, 0, 0 }, // "a,1"
					},
					{
							0,
							{ 0x31, 0x65, 0x2D, 0x32, 0, 0, 0, 0, 0, 0 }, // "1e-2"
					},
					{
							0,
							{ 0xAB, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, // "Left-Pointing Double Angle Quotation Mark"
					},
					{
							-1,
							{ 0x41, 0x42, 0, 0, 0, 0, 0, 0, 0, 0 }, // "AB"
					},
					{
							4,
							{ 0x54, 0x65, 0x73, 0x74, 0x31, 0, 0, 0, 0, 0 }, // "Test1"
					},
					{
							2,
							{ 0x54, 0x65, 0x2A, 0x73, 0x74, 0, 0, 0, 0, 0 }, // "Te*st"
					},
					{
							4,
							{ 0x74, 0x65, 0x73, 0x74, 0x5F, 0x74, 0x65, 0x73, 0x74, 0x65 }, // "test_teste"
					},
					{
							4,
							{ 0x74, 0x65, 0x73, 0x74, 0x20, 0x74, 0x65, 0x73, 0x74, 0 }, // "test test"
					},
					{
							-1,
							{ 0x643, 0x402, 0x716, 0xB05, 0, 0, 0, 0, 0, 0 }, // "كЂܖଅ" (arabic letters),
					},
					{
							-1,
							{ 0x643, 0x402, 0x716, 0xB05, 0x54, 0x65, 0x73, 0x74, 0x30AA, 0x4E21 }, // 0-3 arabic letters, 4-7 latin letters, 8-9 CJK letters
					},
					{
							-1,
							{ 0x4D2, 0x4D6, 0x4DA, 0x4DC, 0, 0, 0, 0, 0, 0 }, // "ӒӖӚӜ" cyrillic letters
					},
					{
							-1,
							{ 0xC2, 0xC3, 0xC4, 0xC5, 0x100, 0x102, 0x104, 0xC7, 0x106, 0x108 }, // "ÂÃÄÅĀĂĄÇĆĈ" rarer latin letters
					},
				};

				for (int j = 0; j < 14; j++) {
					ul_testcase test = cases[j];
					int failed_on_index = -1;
					for (int k = 0; k < 10; k++) {
						char32_t character = test.text[k];
						if (character == 0) {
							break;
						}
						if (!ts->is_valid_letter(character)) {
							failed_on_index = k;
							break;
						}
					}

					if (test.fail_index == -1) {
						CHECK_MESSAGE(test.fail_index == failed_on_index, "In interface ", ts->get_name() + ": In test case ", j, ", the character at index ", failed_on_index, " should have been a letter.");
					} else {
						CHECK_MESSAGE(test.fail_index == failed_on_index, "In interface ", ts->get_name() + ": In test case ", j, ", expected first non-letter at index ", test.fail_index, ", but found at index ", failed_on_index);
					}
				}
			}
		}

		SUBCASE("[TextServer] Strip Diacritics") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (ts->has_feature(TextServer::FEATURE_SHAPING)) {
					CHECK(ts->strip_diacritics(U"ٱلسَّلَامُ عَلَيْكُمْ") == U"ٱلسلام عليكم");
				}

				CHECK(ts->strip_diacritics(U"pêches épinards tomates fraises") == U"peches epinards tomates fraises");
				CHECK(ts->strip_diacritics(U"ΆΈΉΊΌΎΏΪΫϓϔ") == U"ΑΕΗΙΟΥΩΙΥΥΥ");
				CHECK(ts->strip_diacritics(U"άέήίΐϊΰϋόύώ") == U"αεηιιιυυουω");
				CHECK(ts->strip_diacritics(U"ЀЁЃ ЇЌЍӢӤЙ ЎӮӰӲ ӐӒӖӚӜӞ ӦӪ Ӭ Ӵ Ӹ") == U"ЕЕГ ІКИИИИ УУУУ ААЕӘЖЗ ОӨ Э Ч Ы");
				CHECK(ts->strip_diacritics(U"ѐёѓ їќѝӣӥй ўӯӱӳ ӑӓӗӛӝӟ ӧӫ ӭ ӵ ӹ") == U"еег ікииии уууу ааеәжз оө э ч ы");
				CHECK(ts->strip_diacritics(U"ÀÁÂÃÄÅĀĂĄÇĆĈĊČĎÈÉÊËĒĔĖĘĚĜĞĠĢĤÌÍÎÏĨĪĬĮİĴĶĹĻĽÑŃŅŇŊÒÓÔÕÖØŌŎŐƠŔŖŘŚŜŞŠŢŤÙÚÛÜŨŪŬŮŰŲƯŴÝŶŹŻŽ") == U"AAAAAAAAACCCCCDEEEEEEEEEGGGGHIIIIIIIIIJKLLLNNNNŊOOOOOØOOOORRRSSSSTTUUUUUUUUUUUWYYZZZ");
				CHECK(ts->strip_diacritics(U"àáâãäåāăąçćĉċčďèéêëēĕėęěĝğġģĥìíîïĩīĭįĵķĺļľñńņňŋòóôõöøōŏőơŕŗřśŝşšţťùúûüũūŭůűųưŵýÿŷźżž") == U"aaaaaaaaacccccdeeeeeeeeegggghiiiiiiiijklllnnnnŋoooooøoooorrrssssttuuuuuuuuuuuwyyyzzz");
				CHECK(ts->strip_diacritics(U"ǍǏȈǑǪǬȌȎȪȬȮȰǓǕǗǙǛȔȖǞǠǺȀȂȦǢǼǦǴǨǸȆȐȒȘȚȞȨ Ḁ ḂḄḆ Ḉ ḊḌḎḐḒ ḔḖḘḚḜ Ḟ Ḡ ḢḤḦḨḪ ḬḮ ḰḲḴ ḶḸḺḼ ḾṀṂ ṄṆṈṊ ṌṎṐṒ ṔṖ ṘṚṜṞ ṠṢṤṦṨ ṪṬṮṰ ṲṴṶṸṺ") == U"AIIOOOOOOOOOUUUUUUUAAAAAAÆÆGGKNERRSTHE A BBB C DDDDD EEEEE F G HHHHH II KKK LLLL MMM NNNN OOOO PP RRRR SSSSS TTTT UUUUU");
				CHECK(ts->strip_diacritics(U"ǎǐȉȋǒǫǭȍȏȫȭȯȱǔǖǘǚǜȕȗǟǡǻȁȃȧǣǽǧǵǩǹȇȑȓșțȟȩ ḁ ḃḅḇ ḉ ḋḍḏḑḓ ḟ ḡ ḭḯ ḱḳḵ ḷḹḻḽ ḿṁṃ ṅṇṉṋ ṍṏṑṓ ṗṕ ṙṛṝṟ ṡṣṥṧṩ ṫṭṯṱ ṳṵṷṹṻ") == U"aiiiooooooooouuuuuuuaaaaaaææggknerrsthe a bbb c ddddd f g ii kkk llll mmm nnnn oooo pp rrrr sssss tttt uuuuu");
				CHECK(ts->strip_diacritics(U"ṼṾ ẀẂẄẆẈ ẊẌ Ẏ ẐẒẔ") == U"VV WWWWW XX Y ZZZ");
				CHECK(ts->strip_diacritics(U"ṽṿ ẁẃẅẇẉ ẋẍ ẏ ẑẓẕ ẖ ẗẘẙẛ") == U"vv wwwww xx y zzz h twys");
			}
		}

		SUBCASE("[TextServer] Word break") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				{
					String text1 = U"linguistically similar and effectively form";
					//                           14^     22^ 26^         38^
					PackedInt32Array breaks = ts->string_get_word_breaks(text1, "en");
					CHECK(breaks.size() == 10);
					if (breaks.size() == 10) {
						CHECK(breaks[0] == 0);
						CHECK(breaks[1] == 14);
						CHECK(breaks[2] == 15);
						CHECK(breaks[3] == 22);
						CHECK(breaks[4] == 23);
						CHECK(breaks[5] == 26);
						CHECK(breaks[6] == 27);
						CHECK(breaks[7] == 38);
						CHECK(breaks[8] == 39);
						CHECK(breaks[9] == 43);
					}
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) {
					String text2 = U"เป็นภาษาราชการและภาษาประจำชาติของประเทศไทย";
					//				 เป็น ภาษา ราชการ และ ภาษา ประจำ ชาติ ของ ประเทศไทย
					//                 3^   7^    13^ 16^  20^   25^ 29^ 32^

					PackedInt32Array breaks = ts->string_get_word_breaks(text2, "th");
					CHECK(breaks.size() == 18);
					if (breaks.size() == 18) {
						CHECK(breaks[0] == 0);
						CHECK(breaks[1] == 4);
						CHECK(breaks[2] == 4);
						CHECK(breaks[3] == 8);
						CHECK(breaks[4] == 8);
						CHECK(breaks[5] == 14);
						CHECK(breaks[6] == 14);
						CHECK(breaks[7] == 17);
						CHECK(breaks[8] == 17);
						CHECK(breaks[9] == 21);
						CHECK(breaks[10] == 21);
						CHECK(breaks[11] == 26);
						CHECK(breaks[12] == 26);
						CHECK(breaks[13] == 30);
						CHECK(breaks[14] == 30);
						CHECK(breaks[15] == 33);
						CHECK(breaks[16] == 33);
						CHECK(breaks[17] == 42);
					}
				}

				if (ts->has_feature(TextServer::FEATURE_BREAK_ITERATORS)) {
					String text2 = U"U+2764 U+FE0F U+200D U+1F525 ; 13.1 # ❤️‍🔥";

					PackedInt32Array breaks = ts->string_get_character_breaks(text2, "en");
					CHECK(breaks.size() == 39);
					if (breaks.size() == 39) {
						CHECK(breaks[0] == 1);
						CHECK(breaks[1] == 2);
						CHECK(breaks[2] == 3);
						CHECK(breaks[3] == 4);
						CHECK(breaks[4] == 5);
						CHECK(breaks[5] == 6);
						CHECK(breaks[6] == 7);
						CHECK(breaks[7] == 8);
						CHECK(breaks[8] == 9);
						CHECK(breaks[9] == 10);
						CHECK(breaks[10] == 11);
						CHECK(breaks[11] == 12);
						CHECK(breaks[12] == 13);
						CHECK(breaks[13] == 14);
						CHECK(breaks[14] == 15);
						CHECK(breaks[15] == 16);
						CHECK(breaks[16] == 17);
						CHECK(breaks[17] == 18);
						CHECK(breaks[18] == 19);
						CHECK(breaks[19] == 20);
						CHECK(breaks[20] == 21);
						CHECK(breaks[21] == 22);
						CHECK(breaks[22] == 23);
						CHECK(breaks[23] == 24);
						CHECK(breaks[24] == 25);
						CHECK(breaks[25] == 26);
						CHECK(breaks[26] == 27);
						CHECK(breaks[27] == 28);
						CHECK(breaks[28] == 29);
						CHECK(breaks[29] == 30);
						CHECK(breaks[30] == 31);
						CHECK(breaks[31] == 32);
						CHECK(breaks[32] == 33);
						CHECK(breaks[33] == 34);
						CHECK(breaks[34] == 35);
						CHECK(breaks[35] == 36);
						CHECK(breaks[36] == 37);
						CHECK(breaks[37] == 38);
						CHECK(breaks[38] == 42);
					}
				}
			}
		}

		SUBCASE("[TextServer] Text layout: Cluster longer than 255 glyphs") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_FONT_DYNAMIC) || !ts->has_feature(TextServer::FEATURE_SHAPING)) {
					continue;
				}

				// Left to right: "a" with 300 combining acute accents, after a word, so a word boundary is at the cluster's start.
				// Inter composes "a" and the first accent into one glyph, so 299 accent glyphs are expected.
				check_long_cluster(ts, _font_Inter_Regular, _font_Inter_Regular_size, U"xy ", U'a', U'\u0301', 299, U" xy xy", false);
				// A hyphen with 300 accents and a word right after it: a line break follows the cluster with no space, so
				// update_breaks inserts a virtual break space at its end, once.
				check_long_cluster(ts, _font_Inter_Regular, _font_Inter_Regular_size, U"x", U'-', U'\u0301', 300, U"yz yz yz", false);
				// The soft hyphen uses Vazirmatn: Inter has no glyph for it, so the drawn hyphen's glyph could not be looked up.
				// A soft hyphen and an en space with 300 accents, where a line may break after them: every part takes the soft
				// hyphen's or the space's flags, and the last part takes a soft break instead of a virtual space.
				check_long_cluster(ts, _font_Vazirmatn_Regular, _font_Vazirmatn_Regular_size, U"x", U'\u00AD', U'\u0301', 300, U"yz yz yz", false);
				check_long_cluster(ts, _font_Inter_Regular, _font_Inter_Regular_size, U"x", U'\u2002', U'\u0301', 300, U"yz yz yz", false);
				// Ka with 300 visargas, spacing marks: every part has width, so carets, bounds, selection and trimming see them.
				check_long_cluster(ts, _font_NotoSansDevanagari_Regular, _font_NotoSansDevanagari_Regular_size, U"\u0915\u0915 ", U'\u0915', U'\u0903', 300, U" \u0915\u0915 \u0915\u0915", false);
				if (ts->has_feature(TextServer::FEATURE_BIDI_LAYOUT)) {
					// Right to left: beh with 300 fathas, after a word.
					check_long_cluster(ts, _font_Vazirmatn_Regular, _font_Vazirmatn_Regular_size, U"\u0628\u0628 ", U'\u0628', U'\u064E', 300, U" \u0628\u0628 \u0628\u0628", true);
				}
			}
		}

		SUBCASE("[TextServer] Buffer invalidation") {
			for (int i = 0; i < TextServerManager::get_singleton()->get_interface_count(); i++) {
				Ref<TextServer> ts = TextServerManager::get_singleton()->get_interface(i);
				REQUIRE_OR_RETURN(ts.is_valid(), "Invalid TS interface.");

				if (!ts->has_feature(TextServer::FEATURE_SIMPLE_LAYOUT)) {
					continue;
				}

				RID font1 = ts->create_font();
				ts->font_set_data_ptr(font1, _font_Inter_Regular, _font_Inter_Regular_size);

				Array font = { font1 };
				RID ctx = ts->create_shaped_text();
				CHECK_FALSE_MESSAGE(ctx == RID(), "Creating text buffer failed.");
				bool ok = ts->shaped_text_add_string(ctx, "T", font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
				int gl_size = ts->shaped_text_get_glyph_count(ctx);
				CHECK_MESSAGE(gl_size == 1, "Shaping failed, invalid glyph count");

				ok = ts->shaped_text_add_object(ctx, "key", Size2(20, 20), INLINE_ALIGNMENT_CENTER, 1, 0.0);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
				gl_size = ts->shaped_text_get_glyph_count(ctx);
				CHECK_MESSAGE(gl_size == 2, "Shaping failed, invalid glyph count");

				ok = ts->shaped_text_add_string(ctx, "B", font, 16);
				CHECK_FALSE_MESSAGE(!ok, "Adding text to the buffer failed.");
				gl_size = ts->shaped_text_get_glyph_count(ctx);
				CHECK_MESSAGE(gl_size == 3, "Shaping failed, invalid glyph count");

				ts->free_rid(ctx);

				for (int j = 0; j < font.size(); j++) {
					ts->free_rid(font[j]);
				}
				font.clear();
			}
		}
	}
}

} // namespace TestTextServer

#endif // TOOLS_ENABLED
