using System.Collections.Generic;
using System.Collections.Frozen;

namespace Godot
{
    /// <summary>
    /// This class contains color constants created from standardized color names.
    /// The standardized color set is based on the X11 and .NET color names.
    /// </summary>
    public static class Colors
    {
        // Color names and values are derived from core/math/color_names.inc
        internal static readonly FrozenDictionary<string, Color> NamedColors = new Dictionary<string, Color> {
            { "ALICEBLUE", Colors.AliceBlue },
            { "ANTIQUEWHITE", Colors.AntiqueWhite },
            { "AQUA", Colors.Aqua },
            { "AQUAMARINE", Colors.Aquamarine },
            { "AZURE", Colors.Azure },
            { "BEIGE", Colors.Beige },
            { "BISQUE", Colors.Bisque },
            { "BLACK", Colors.Black },
            { "BLANCHEDALMOND", Colors.BlanchedAlmond },
            { "BLUE", Colors.Blue },
            { "BLUEVIOLET", Colors.BlueViolet },
            { "BROWN", Colors.Brown },
            { "BURLYWOOD", Colors.Burlywood },
            { "CADETBLUE", Colors.CadetBlue },
            { "CHARTREUSE", Colors.Chartreuse },
            { "CHOCOLATE", Colors.Chocolate },
            { "CORAL", Colors.Coral },
            { "CORNFLOWERBLUE", Colors.CornflowerBlue },
            { "CORNSILK", Colors.Cornsilk },
            { "CRIMSON", Colors.Crimson },
            { "CYAN", Colors.Cyan },
            { "DARKBLUE", Colors.DarkBlue },
            { "DARKCYAN", Colors.DarkCyan },
            { "DARKGOLDENROD", Colors.DarkGoldenrod },
            { "DARKGRAY", Colors.DarkGray },
            { "DARKGREEN", Colors.DarkGreen },
            { "DARKKHAKI", Colors.DarkKhaki },
            { "DARKMAGENTA", Colors.DarkMagenta },
            { "DARKOLIVEGREEN", Colors.DarkOliveGreen },
            { "DARKORANGE", Colors.DarkOrange },
            { "DARKORCHID", Colors.DarkOrchid },
            { "DARKRED", Colors.DarkRed },
            { "DARKSALMON", Colors.DarkSalmon },
            { "DARKSEAGREEN", Colors.DarkSeaGreen },
            { "DARKSLATEBLUE", Colors.DarkSlateBlue },
            { "DARKSLATEGRAY", Colors.DarkSlateGray },
            { "DARKTURQUOISE", Colors.DarkTurquoise },
            { "DARKVIOLET", Colors.DarkViolet },
            { "DEEPPINK", Colors.DeepPink },
            { "DEEPSKYBLUE", Colors.DeepSkyBlue },
            { "DIMGRAY", Colors.DimGray },
            { "DODGERBLUE", Colors.DodgerBlue },
            { "FIREBRICK", Colors.Firebrick },
            { "FLORALWHITE", Colors.FloralWhite },
            { "FORESTGREEN", Colors.ForestGreen },
            { "FUCHSIA", Colors.Fuchsia },
            { "GAINSBORO", Colors.Gainsboro },
            { "GHOSTWHITE", Colors.GhostWhite },
            { "GOLD", Colors.Gold },
            { "GOLDENROD", Colors.Goldenrod },
            { "GRAY", Colors.Gray },
            { "GREEN", Colors.Green },
            { "GREENYELLOW", Colors.GreenYellow },
            { "HONEYDEW", Colors.Honeydew },
            { "HOTPINK", Colors.HotPink },
            { "INDIANRED", Colors.IndianRed },
            { "INDIGO", Colors.Indigo },
            { "IVORY", Colors.Ivory },
            { "KHAKI", Colors.Khaki },
            { "LAVENDER", Colors.Lavender },
            { "LAVENDERBLUSH", Colors.LavenderBlush },
            { "LAWNGREEN", Colors.LawnGreen },
            { "LEMONCHIFFON", Colors.LemonChiffon },
            { "LIGHTBLUE", Colors.LightBlue },
            { "LIGHTCORAL", Colors.LightCoral },
            { "LIGHTCYAN", Colors.LightCyan },
            { "LIGHTGOLDENROD", Colors.LightGoldenrod },
            { "LIGHTGRAY", Colors.LightGray },
            { "LIGHTGREEN", Colors.LightGreen },
            { "LIGHTPINK", Colors.LightPink },
            { "LIGHTSALMON", Colors.LightSalmon },
            { "LIGHTSEAGREEN", Colors.LightSeaGreen },
            { "LIGHTSKYBLUE", Colors.LightSkyBlue },
            { "LIGHTSLATEGRAY", Colors.LightSlateGray },
            { "LIGHTSTEELBLUE", Colors.LightSteelBlue },
            { "LIGHTYELLOW", Colors.LightYellow },
            { "LIME", Colors.Lime },
            { "LIMEGREEN", Colors.LimeGreen },
            { "LINEN", Colors.Linen },
            { "MAGENTA", Colors.Magenta },
            { "MAROON", Colors.Maroon },
            { "MEDIUMAQUAMARINE", Colors.MediumAquamarine },
            { "MEDIUMBLUE", Colors.MediumBlue },
            { "MEDIUMORCHID", Colors.MediumOrchid },
            { "MEDIUMPURPLE", Colors.MediumPurple },
            { "MEDIUMSEAGREEN", Colors.MediumSeaGreen },
            { "MEDIUMSLATEBLUE", Colors.MediumSlateBlue },
            { "MEDIUMSPRINGGREEN", Colors.MediumSpringGreen },
            { "MEDIUMTURQUOISE", Colors.MediumTurquoise },
            { "MEDIUMVIOLETRED", Colors.MediumVioletRed },
            { "MIDNIGHTBLUE", Colors.MidnightBlue },
            { "MINTCREAM", Colors.MintCream },
            { "MISTYROSE", Colors.MistyRose },
            { "MOCCASIN", Colors.Moccasin },
            { "NAVAJOWHITE", Colors.NavajoWhite },
            { "NAVYBLUE", Colors.NavyBlue },
            { "OLDLACE", Colors.OldLace },
            { "OLIVE", Colors.Olive },
            { "OLIVEDRAB", Colors.OliveDrab },
            { "ORANGE", Colors.Orange },
            { "ORANGERED", Colors.OrangeRed },
            { "ORCHID", Colors.Orchid },
            { "PALEGOLDENROD", Colors.PaleGoldenrod },
            { "PALEGREEN", Colors.PaleGreen },
            { "PALETURQUOISE", Colors.PaleTurquoise },
            { "PALEVIOLETRED", Colors.PaleVioletRed },
            { "PAPAYAWHIP", Colors.PapayaWhip },
            { "PEACHPUFF", Colors.PeachPuff },
            { "PERU", Colors.Peru },
            { "PINK", Colors.Pink },
            { "PLUM", Colors.Plum },
            { "POWDERBLUE", Colors.PowderBlue },
            { "PURPLE", Colors.Purple },
            { "REBECCAPURPLE", Colors.RebeccaPurple },
            { "RED", Colors.Red },
            { "ROSYBROWN", Colors.RosyBrown },
            { "ROYALBLUE", Colors.RoyalBlue },
            { "SADDLEBROWN", Colors.SaddleBrown },
            { "SALMON", Colors.Salmon },
            { "SANDYBROWN", Colors.SandyBrown },
            { "SEAGREEN", Colors.SeaGreen },
            { "SEASHELL", Colors.Seashell },
            { "SIENNA", Colors.Sienna },
            { "SILVER", Colors.Silver },
            { "SKYBLUE", Colors.SkyBlue },
            { "SLATEBLUE", Colors.SlateBlue },
            { "SLATEGRAY", Colors.SlateGray },
            { "SNOW", Colors.Snow },
            { "SPRINGGREEN", Colors.SpringGreen },
            { "STEELBLUE", Colors.SteelBlue },
            { "TAN", Colors.Tan },
            { "TEAL", Colors.Teal },
            { "THISTLE", Colors.Thistle },
            { "TOMATO", Colors.Tomato },
            { "TRANSPARENT", Colors.Transparent },
            { "TURQUOISE", Colors.Turquoise },
            { "VIOLET", Colors.Violet },
            { "WEBGRAY", Colors.WebGray },
            { "WEBGREEN", Colors.WebGreen },
            { "WEBMAROON", Colors.WebMaroon },
            { "WEBPURPLE", Colors.WebPurple },
            { "WHEAT", Colors.Wheat },
            { "WHITE", Colors.White },
            { "WHITESMOKE", Colors.WhiteSmoke },
            { "YELLOW", Colors.Yellow },
            { "YELLOWGREEN", Colors.YellowGreen },
        }.ToFrozenDictionary();

        /// <summary>
        /// Alice blue color.
        /// </summary>
        public static Color AliceBlue => new Color(0xF0F8FFFF);
        /// <summary>
        /// Antique white color.
        /// </summary>
        public static Color AntiqueWhite => new Color(0xFAEBD7FF);
        /// <summary>
        /// Aqua color.
        /// </summary>
        public static Color Aqua => new Color(0x00FFFFFF);
        /// <summary>
        /// Aquamarine color.
        /// </summary>
        public static Color Aquamarine => new Color(0x7FFFD4FF);
        /// <summary>
        /// Azure color.
        /// </summary>
        public static Color Azure => new Color(0xF0FFFFFF);
        /// <summary>
        /// Beige color.
        /// </summary>
        public static Color Beige => new Color(0xF5F5DCFF);
        /// <summary>
        /// Bisque color.
        /// </summary>
        public static Color Bisque => new Color(0xFFE4C4FF);
        /// <summary>
        /// Black color. Note that <c>default(Color)</c> is transparent black, with an alpha of 0, not this color.
        /// </summary>
        public static Color Black => new Color(0x000000FF);
        /// <summary>
        /// Blanched almond color.
        /// </summary>
        public static Color BlanchedAlmond => new Color(0xFFEBCDFF);
        /// <summary>
        /// Blue color.
        /// </summary>
        public static Color Blue => new Color(0x0000FFFF);
        /// <summary>
        /// Blue violet color.
        /// </summary>
        public static Color BlueViolet => new Color(0x8A2BE2FF);
        /// <summary>
        /// Brown color.
        /// </summary>
        public static Color Brown => new Color(0xA52A2AFF);
        /// <summary>
        /// Burlywood color.
        /// </summary>
        public static Color Burlywood => new Color(0xDEB887FF);
        /// <summary>
        /// Cadet blue color.
        /// </summary>
        public static Color CadetBlue => new Color(0x5F9EA0FF);
        /// <summary>
        /// Chartreuse color.
        /// </summary>
        public static Color Chartreuse => new Color(0x7FFF00FF);
        /// <summary>
        /// Chocolate color.
        /// </summary>
        public static Color Chocolate => new Color(0xD2691EFF);
        /// <summary>
        /// Coral color.
        /// </summary>
        public static Color Coral => new Color(0xFF7F50FF);
        /// <summary>
        /// Cornflower blue color.
        /// </summary>
        public static Color CornflowerBlue => new Color(0x6495EDFF);
        /// <summary>
        /// Cornsilk color.
        /// </summary>
        public static Color Cornsilk => new Color(0xFFF8DCFF);
        /// <summary>
        /// Crimson color.
        /// </summary>
        public static Color Crimson => new Color(0xDC143CFF);
        /// <summary>
        /// Cyan color.
        /// </summary>
        public static Color Cyan => new Color(0x00FFFFFF);
        /// <summary>
        /// Dark blue color.
        /// </summary>
        public static Color DarkBlue => new Color(0x00008BFF);
        /// <summary>
        /// Dark cyan color.
        /// </summary>
        public static Color DarkCyan => new Color(0x008B8BFF);
        /// <summary>
        /// Dark goldenrod color.
        /// </summary>
        public static Color DarkGoldenrod => new Color(0xB8860BFF);
        /// <summary>
        /// Dark gray color.
        /// </summary>
        public static Color DarkGray => new Color(0xA9A9A9FF);
        /// <summary>
        /// Dark green color.
        /// </summary>
        public static Color DarkGreen => new Color(0x006400FF);
        /// <summary>
        /// Dark khaki color.
        /// </summary>
        public static Color DarkKhaki => new Color(0xBDB76BFF);
        /// <summary>
        /// Dark magenta color.
        /// </summary>
        public static Color DarkMagenta => new Color(0x8B008BFF);
        /// <summary>
        /// Dark olive green color.
        /// </summary>
        public static Color DarkOliveGreen => new Color(0x556B2FFF);
        /// <summary>
        /// Dark orange color.
        /// </summary>
        public static Color DarkOrange => new Color(0xFF8C00FF);
        /// <summary>
        /// Dark orchid color.
        /// </summary>
        public static Color DarkOrchid => new Color(0x9932CCFF);
        /// <summary>
        /// Dark red color.
        /// </summary>
        public static Color DarkRed => new Color(0x8B0000FF);
        /// <summary>
        /// Dark salmon color.
        /// </summary>
        public static Color DarkSalmon => new Color(0xE9967AFF);
        /// <summary>
        /// Dark sea green color.
        /// </summary>
        public static Color DarkSeaGreen => new Color(0x8FBC8FFF);
        /// <summary>
        /// Dark slate blue color.
        /// </summary>
        public static Color DarkSlateBlue => new Color(0x483D8BFF);
        /// <summary>
        /// Dark slate gray color.
        /// </summary>
        public static Color DarkSlateGray => new Color(0x2F4F4FFF);
        /// <summary>
        /// Dark turquoise color.
        /// </summary>
        public static Color DarkTurquoise => new Color(0x00CED1FF);
        /// <summary>
        /// Dark violet color.
        /// </summary>
        public static Color DarkViolet => new Color(0x9400D3FF);
        /// <summary>
        /// Deep pink color.
        /// </summary>
        public static Color DeepPink => new Color(0xFF1493FF);
        /// <summary>
        /// Deep sky blue color.
        /// </summary>
        public static Color DeepSkyBlue => new Color(0x00BFFFFF);
        /// <summary>
        /// Dim gray color.
        /// </summary>
        public static Color DimGray => new Color(0x696969FF);
        /// <summary>
        /// Dodger blue color.
        /// </summary>
        public static Color DodgerBlue => new Color(0x1E90FFFF);
        /// <summary>
        /// Firebrick color.
        /// </summary>
        public static Color Firebrick => new Color(0xB22222FF);
        /// <summary>
        /// Floral white color.
        /// </summary>
        public static Color FloralWhite => new Color(0xFFFAF0FF);
        /// <summary>
        /// Forest green color.
        /// </summary>
        public static Color ForestGreen => new Color(0x228B22FF);
        /// <summary>
        /// Fuchsia color.
        /// </summary>
        public static Color Fuchsia => new Color(0xFF00FFFF);
        /// <summary>
        /// Gainsboro color.
        /// </summary>
        public static Color Gainsboro => new Color(0xDCDCDCFF);
        /// <summary>
        /// Ghost white color.
        /// </summary>
        public static Color GhostWhite => new Color(0xF8F8FFFF);
        /// <summary>
        /// Gold color.
        /// </summary>
        public static Color Gold => new Color(0xFFD700FF);
        /// <summary>
        /// Goldenrod color.
        /// </summary>
        public static Color Goldenrod => new Color(0xDAA520FF);
        /// <summary>
        /// Gray color.
        /// </summary>
        public static Color Gray => new Color(0xBEBEBEFF);
        /// <summary>
        /// Green color.
        /// </summary>
        public static Color Green => new Color(0x00FF00FF);
        /// <summary>
        /// Green yellow color.
        /// </summary>
        public static Color GreenYellow => new Color(0xADFF2FFF);
        /// <summary>
        /// Honeydew color.
        /// </summary>
        public static Color Honeydew => new Color(0xF0FFF0FF);
        /// <summary>
        /// Hot pink color.
        /// </summary>
        public static Color HotPink => new Color(0xFF69B4FF);
        /// <summary>
        /// Indian red color.
        /// </summary>
        public static Color IndianRed => new Color(0xCD5C5CFF);
        /// <summary>
        /// Indigo color.
        /// </summary>
        public static Color Indigo => new Color(0x4B0082FF);
        /// <summary>
        /// Ivory color.
        /// </summary>
        public static Color Ivory => new Color(0xFFFFF0FF);
        /// <summary>
        /// Khaki color.
        /// </summary>
        public static Color Khaki => new Color(0xF0E68CFF);
        /// <summary>
        /// Lavender color.
        /// </summary>
        public static Color Lavender => new Color(0xE6E6FAFF);
        /// <summary>
        /// Lavender blush color.
        /// </summary>
        public static Color LavenderBlush => new Color(0xFFF0F5FF);
        /// <summary>
        /// Lawn green color.
        /// </summary>
        public static Color LawnGreen => new Color(0x7CFC00FF);
        /// <summary>
        /// Lemon chiffon color.
        /// </summary>
        public static Color LemonChiffon => new Color(0xFFFACDFF);
        /// <summary>
        /// Light blue color.
        /// </summary>
        public static Color LightBlue => new Color(0xADD8E6FF);
        /// <summary>
        /// Light coral color.
        /// </summary>
        public static Color LightCoral => new Color(0xF08080FF);
        /// <summary>
        /// Light cyan color.
        /// </summary>
        public static Color LightCyan => new Color(0xE0FFFFFF);
        /// <summary>
        /// Light goldenrod color.
        /// </summary>
        public static Color LightGoldenrod => new Color(0xFAFAD2FF);
        /// <summary>
        /// Light gray color.
        /// </summary>
        public static Color LightGray => new Color(0xD3D3D3FF);
        /// <summary>
        /// Light green color.
        /// </summary>
        public static Color LightGreen => new Color(0x90EE90FF);
        /// <summary>
        /// Light pink color.
        /// </summary>
        public static Color LightPink => new Color(0xFFB6C1FF);
        /// <summary>
        /// Light salmon color.
        /// </summary>
        public static Color LightSalmon => new Color(0xFFA07AFF);
        /// <summary>
        /// Light sea green color.
        /// </summary>
        public static Color LightSeaGreen => new Color(0x20B2AAFF);
        /// <summary>
        /// Light sky blue color.
        /// </summary>
        public static Color LightSkyBlue => new Color(0x87CEFAFF);
        /// <summary>
        /// Light slate gray color.
        /// </summary>
        public static Color LightSlateGray => new Color(0x778899FF);
        /// <summary>
        /// Light steel blue color.
        /// </summary>
        public static Color LightSteelBlue => new Color(0xB0C4DEFF);
        /// <summary>
        /// Light yellow color.
        /// </summary>
        public static Color LightYellow => new Color(0xFFFFE0FF);
        /// <summary>
        /// Lime color.
        /// </summary>
        public static Color Lime => new Color(0x00FF00FF);
        /// <summary>
        /// Lime green color.
        /// </summary>
        public static Color LimeGreen => new Color(0x32CD32FF);
        /// <summary>
        /// Linen color.
        /// </summary>
        public static Color Linen => new Color(0xFAF0E6FF);
        /// <summary>
        /// Magenta color.
        /// </summary>
        public static Color Magenta => new Color(0xFF00FFFF);
        /// <summary>
        /// Maroon color.
        /// </summary>
        public static Color Maroon => new Color(0xB03060FF);
        /// <summary>
        /// Medium aquamarine color.
        /// </summary>
        public static Color MediumAquamarine => new Color(0x66CDAAFF);
        /// <summary>
        /// Medium blue color.
        /// </summary>
        public static Color MediumBlue => new Color(0x0000CDFF);
        /// <summary>
        /// Medium orchid color.
        /// </summary>
        public static Color MediumOrchid => new Color(0xBA55D3FF);
        /// <summary>
        /// Medium purple color.
        /// </summary>
        public static Color MediumPurple => new Color(0x9370DBFF);
        /// <summary>
        /// Medium sea green color.
        /// </summary>
        public static Color MediumSeaGreen => new Color(0x3CB371FF);
        /// <summary>
        /// Medium slate blue color.
        /// </summary>
        public static Color MediumSlateBlue => new Color(0x7B68EEFF);
        /// <summary>
        /// Medium spring green color.
        /// </summary>
        public static Color MediumSpringGreen => new Color(0x00FA9AFF);
        /// <summary>
        /// Medium turquoise color.
        /// </summary>
        public static Color MediumTurquoise => new Color(0x48D1CCFF);
        /// <summary>
        /// Medium violet red color.
        /// </summary>
        public static Color MediumVioletRed => new Color(0xC71585FF);
        /// <summary>
        /// Midnight blue color.
        /// </summary>
        public static Color MidnightBlue => new Color(0x191970FF);
        /// <summary>
        /// Mint cream color.
        /// </summary>
        public static Color MintCream => new Color(0xF5FFFAFF);
        /// <summary>
        /// Misty rose color.
        /// </summary>
        public static Color MistyRose => new Color(0xFFE4E1FF);
        /// <summary>
        /// Moccasin color.
        /// </summary>
        public static Color Moccasin => new Color(0xFFE4B5FF);
        /// <summary>
        /// Navajo white color.
        /// </summary>
        public static Color NavajoWhite => new Color(0xFFDEADFF);
        /// <summary>
        /// Navy blue color.
        /// </summary>
        public static Color NavyBlue => new Color(0x000080FF);
        /// <summary>
        /// Old lace color.
        /// </summary>
        public static Color OldLace => new Color(0xFDF5E6FF);
        /// <summary>
        /// Olive color.
        /// </summary>
        public static Color Olive => new Color(0x808000FF);
        /// <summary>
        /// Olive drab color.
        /// </summary>
        public static Color OliveDrab => new Color(0x6B8E23FF);
        /// <summary>
        /// Orange color.
        /// </summary>
        public static Color Orange => new Color(0xFFA500FF);
        /// <summary>
        /// Orange red color.
        /// </summary>
        public static Color OrangeRed => new Color(0xFF4500FF);
        /// <summary>
        /// Orchid color.
        /// </summary>
        public static Color Orchid => new Color(0xDA70D6FF);
        /// <summary>
        /// Pale goldenrod color.
        /// </summary>
        public static Color PaleGoldenrod => new Color(0xEEE8AAFF);
        /// <summary>
        /// Pale green color.
        /// </summary>
        public static Color PaleGreen => new Color(0x98FB98FF);
        /// <summary>
        /// Pale turquoise color.
        /// </summary>
        public static Color PaleTurquoise => new Color(0xAFEEEEFF);
        /// <summary>
        /// Pale violet red color.
        /// </summary>
        public static Color PaleVioletRed => new Color(0xDB7093FF);
        /// <summary>
        /// Papaya whip color.
        /// </summary>
        public static Color PapayaWhip => new Color(0xFFEFD5FF);
        /// <summary>
        /// Peach puff color.
        /// </summary>
        public static Color PeachPuff => new Color(0xFFDAB9FF);
        /// <summary>
        /// Peru color.
        /// </summary>
        public static Color Peru => new Color(0xCD853FFF);
        /// <summary>
        /// Pink color.
        /// </summary>
        public static Color Pink => new Color(0xFFC0CBFF);
        /// <summary>
        /// Plum color.
        /// </summary>
        public static Color Plum => new Color(0xDDA0DDFF);
        /// <summary>
        /// Powder blue color.
        /// </summary>
        public static Color PowderBlue => new Color(0xB0E0E6FF);
        /// <summary>
        /// Purple color.
        /// </summary>
        public static Color Purple => new Color(0xA020F0FF);
        /// <summary>
        /// Rebecca purple color.
        /// </summary>
        public static Color RebeccaPurple => new Color(0x663399FF);
        /// <summary>
        /// Red color.
        /// </summary>
        public static Color Red => new Color(0xFF0000FF);
        /// <summary>
        /// Rosy brown color.
        /// </summary>
        public static Color RosyBrown => new Color(0xBC8F8FFF);
        /// <summary>
        /// Royal blue color.
        /// </summary>
        public static Color RoyalBlue => new Color(0x4169E1FF);
        /// <summary>
        /// Saddle brown color.
        /// </summary>
        public static Color SaddleBrown => new Color(0x8B4513FF);
        /// <summary>
        /// Salmon color.
        /// </summary>
        public static Color Salmon => new Color(0xFA8072FF);
        /// <summary>
        /// Sandy brown color.
        /// </summary>
        public static Color SandyBrown => new Color(0xF4A460FF);
        /// <summary>
        /// Sea green color.
        /// </summary>
        public static Color SeaGreen => new Color(0x2E8B57FF);
        /// <summary>
        /// Seashell color.
        /// </summary>
        public static Color Seashell => new Color(0xFFF5EEFF);
        /// <summary>
        /// Sienna color.
        /// </summary>
        public static Color Sienna => new Color(0xA0522DFF);
        /// <summary>
        /// Silver color.
        /// </summary>
        public static Color Silver => new Color(0xC0C0C0FF);
        /// <summary>
        /// Sky blue color.
        /// </summary>
        public static Color SkyBlue => new Color(0x87CEEBFF);
        /// <summary>
        /// Slate blue color.
        /// </summary>
        public static Color SlateBlue => new Color(0x6A5ACDFF);
        /// <summary>
        /// Slate gray color.
        /// </summary>
        public static Color SlateGray => new Color(0x708090FF);
        /// <summary>
        /// Snow color.
        /// </summary>
        public static Color Snow => new Color(0xFFFAFAFF);
        /// <summary>
        /// Spring green color.
        /// </summary>
        public static Color SpringGreen => new Color(0x00FF7FFF);
        /// <summary>
        /// Steel blue color.
        /// </summary>
        public static Color SteelBlue => new Color(0x4682B4FF);
        /// <summary>
        /// Tan color.
        /// </summary>
        public static Color Tan => new Color(0xD2B48CFF);
        /// <summary>
        /// Teal color.
        /// </summary>
        public static Color Teal => new Color(0x008080FF);
        /// <summary>
        /// Thistle color.
        /// </summary>
        public static Color Thistle => new Color(0xD8BFD8FF);
        /// <summary>
        /// Tomato color.
        /// </summary>
        public static Color Tomato => new Color(0xFF6347FF);
        /// <summary>
        /// Transparent color (white with zero alpha).
        /// </summary>
        public static Color Transparent => new Color(0xFFFFFF00);
        /// <summary>
        /// Turquoise color.
        /// </summary>
        public static Color Turquoise => new Color(0x40E0D0FF);
        /// <summary>
        /// Violet color.
        /// </summary>
        public static Color Violet => new Color(0xEE82EEFF);
        /// <summary>
        /// Web gray color.
        /// </summary>
        public static Color WebGray => new Color(0x808080FF);
        /// <summary>
        /// Web green color.
        /// </summary>
        public static Color WebGreen => new Color(0x008000FF);
        /// <summary>
        /// Web maroon color.
        /// </summary>
        public static Color WebMaroon => new Color(0x800000FF);
        /// <summary>
        /// Web purple color.
        /// </summary>
        public static Color WebPurple => new Color(0x800080FF);
        /// <summary>
        /// Wheat color.
        /// </summary>
        public static Color Wheat => new Color(0xF5DEB3FF);
        /// <summary>
        /// White color.
        /// </summary>
        public static Color White => new Color(0xFFFFFFFF);
        /// <summary>
        /// White smoke color.
        /// </summary>
        public static Color WhiteSmoke => new Color(0xF5F5F5FF);
        /// <summary>
        /// Yellow color.
        /// </summary>
        public static Color Yellow => new Color(0xFFFF00FF);
        /// <summary>
        /// Yellow green color.
        /// </summary>
        public static Color YellowGreen => new Color(0x9ACD32FF);
    }
}
