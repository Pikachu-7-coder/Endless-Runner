using UnityEngine;

namespace EndlessRunner
{
    public enum ThemeId
    {
        CitySprint = 0,
        NeonVanguard = 1
    }

    /// <summary>
    /// Single source of truth for all colors, lighting moods, and UI tokens across both themes.
    /// Derived directly from theme_default.json and theme_hero_a.json.
    /// </summary>
    public sealed class ThemePalette
    {
        public ThemeId Id;
        public string DisplayName;
        public string GameTitle;
        public string Subtitle;

        public Color SkyTop;
        public Color SkyHorizon;
        public Color SkyGround;

        public Color SunColor;
        public float SunIntensity;
        public Vector3 SunEuler;

        public Color AmbientSky;
        public Color AmbientEquator;
        public Color AmbientGround;

        public Color FogColor;
        public float FogDensity;
        public Color HorizonMistColor;

        public float BloomIntensity;
        public float BloomThreshold;
        public float BloomScatter;
        public float PostExposure;
        public float VignetteIntensity;
        public float Saturation;
        public float Contrast;
        public Color SplitShadow;
        public Color SplitHighlight;

        public float ReflectionIntensity;
        public float PlanarReflectionStrength;
        public float EmissiveGain;
        public bool IsNightRain;

        public Color UiPrimary;
        public Color UiSecondary;
        public Color UiAccent;
        public Color UiPanelBg;
        public Color UiScrim;
        public Color UiText;
        public Color UiTextMuted;
        public Color HudCoin;
        public Color PowerMagnet;
        public Color PowerJetpack;
        public Color PowerMultiplier;
        public Color ParticleDust;
        public Color ParticleSpark;
    }

    public static class Palette
    {
        public static readonly ThemePalette CitySprint = new ThemePalette
        {
            Id = ThemeId.CitySprint,
            DisplayName = "TEMPLATE",
            GameTitle = "ENDLESS RUNNER",
            Subtitle = "CITY SPRINT",

            SkyTop = Hex("#3B82F6"),
            SkyHorizon = Hex("#BAE6FD"),
            SkyGround = Hex("#6B8E6E"),

            SunColor = Hex("#FFF4E3"),
            SunIntensity = 1.18f,
            SunEuler = new Vector3(42f, -30f, 0f),

            AmbientSky = Hex("#A9D0F5"),
            AmbientEquator = Hex("#D6E0EB"),
            AmbientGround = Hex("#69756B"),

            FogColor = Hex("#C6E4FA"),
            FogDensity = 0.0086f,
            HorizonMistColor = HexAlpha("#E6F2FF", 0.34f),

            BloomIntensity = 0.44f,
            BloomThreshold = 0.96f,
            BloomScatter = 0.62f,
            PostExposure = 0.12f,
            VignetteIntensity = 0.18f,
            Saturation = 10f,
            Contrast = 8f,
            SplitShadow = Hex("#526B8F"),
            SplitHighlight = Hex("#FFE9C2"),

            ReflectionIntensity = 1.05f,
            PlanarReflectionStrength = 0.0f,
            EmissiveGain = 2.0f,
            IsNightRain = false,

            UiPrimary = Hex("#2563EB"),
            UiSecondary = Hex("#F8FAFC"),
            UiAccent = Hex("#FF7849"),
            UiPanelBg = HexAlpha("#0B1120", 0.93f),
            UiScrim = HexAlpha("#0B1120", 0.68f),
            UiText = Hex("#F8FAFC"),
            UiTextMuted = HexAlpha("#CBD5E1", 0.85f),
            HudCoin = Hex("#FFE156"),
            PowerMagnet = Hex("#EF4444"),
            PowerJetpack = Hex("#4ADE80"),
            PowerMultiplier = Hex("#C084FC"),
            ParticleDust = Hex("#E8E1D5"),
            ParticleSpark = Hex("#38F2FF")
        };

        public static readonly ThemePalette NeonVanguard = new ThemePalette
        {
            Id = ThemeId.NeonVanguard,
            DisplayName = "HERO A",
            GameTitle = "NEON VANGUARD",
            Subtitle = "CYBER NIGHT",

            SkyTop = Hex("#09041A"),
            SkyHorizon = Hex("#3B135E"),
            SkyGround = Hex("#100B24"),

            SunColor = Hex("#C8D8EC"),
            SunIntensity = 0.92f,
            SunEuler = new Vector3(48f, -26f, 0f),

            AmbientSky = Hex("#6329C4"),
            AmbientEquator = Hex("#312059"),
            AmbientGround = Hex("#191036"),

            FogColor = Hex("#1F0D42"),
            FogDensity = 0.0135f,
            HorizonMistColor = HexAlpha("#7C2AE8", 0.32f),

            BloomIntensity = 0.95f,
            BloomThreshold = 0.82f,
            BloomScatter = 0.70f,
            PostExposure = 0.24f,
            VignetteIntensity = 0.26f,
            Saturation = 15f,
            Contrast = 13f,
            SplitShadow = Hex("#1E124A"),
            SplitHighlight = Hex("#7CEBFF"),

            ReflectionIntensity = 1.20f,
            PlanarReflectionStrength = 0.0f,
            EmissiveGain = 3.0f,
            IsNightRain = true,

            UiPrimary = Hex("#FF2E97"),
            UiSecondary = Hex("#00F0FF"),
            UiAccent = Hex("#FACC15"),
            UiPanelBg = HexAlpha("#09041A", 0.94f),
            UiScrim = HexAlpha("#09041A", 0.78f),
            UiText = Hex("#E0F2FE"),
            UiTextMuted = HexAlpha("#A5B4FC", 0.85f),
            HudCoin = Hex("#7CF7FF"),
            PowerMagnet = Hex("#38BDF8"),
            PowerJetpack = Hex("#FF2E97"),
            PowerMultiplier = Hex("#FACC15"),
            ParticleDust = Hex("#A78BFA"),
            ParticleSpark = Hex("#00F0FF")
        };

        public static ThemePalette Current { get; private set; } = CitySprint;

        public static ThemePalette Get(ThemeId id) =>
            id == ThemeId.NeonVanguard ? NeonVanguard : CitySprint;

        public static void SetActive(ThemeId id)
        {
            Current = Get(id);
        }

        public static Color Hex(string hex)
        {
            return ColorUtility.TryParseHtmlString(hex, out Color c) ? c : new Color(0.95f, 0.3f, 0.6f, 1f);
        }

        public static Color HexAlpha(string hex, float alpha)
        {
            Color c = Hex(hex);
            c.a = alpha;
            return c;
        }
    }
}
