using UnityEngine;

namespace EndlessRunner
{
    /// <summary>
    /// GPU-instanced additive HDR particle system suite powered by URP bloom:
    /// coin sparkles, power-up shock bursts, hit embers, slide sparks, jetpack plasma,
    /// footstep dust, ambient atmospheric dust/neon rain, and dynamic speed lines.
    /// </summary>
    public class VfxManager : MonoBehaviour
    {
        ParticleSystem _coinBurst;
        ParticleSystem _powerBurst;
        ParticleSystem _hitSparks;
        ParticleSystem _dustPuffs;
        ParticleSystem _confetti;
        ParticleSystem _ambientMotes;
        ParticleSystem _nightRain;
        ParticleSystem _speedLines;
        ParticleSystem _jetpackTrail;
        ParticleSystem _slideSparks;

        Material _additiveHdrMat;
        Material _alphaSoftMat;
        Texture2D _softCircleTex;
        Texture2D _streakTex;

        float _slideEmitTimer;

        void Awake()
        {
            _softCircleTex = CreateSoftCircleTexture(64);
            _streakTex = CreateStreakTexture(16, 64);

            Shader unlitSh = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            if (unlitSh == null) unlitSh = Shader.Find("Sprites/Default");

            _additiveHdrMat = MakeParticleMaterial(unlitSh, _softCircleTex, true);
            _alphaSoftMat = MakeParticleMaterial(unlitSh, _softCircleTex, false);
            Material streakMat = MakeParticleMaterial(unlitSh, _streakTex, true);

            _coinBurst = CreateBurst("PS_CoinBurst", _additiveHdrMat, 18, 0.42f, 0.22f, 5.2f, 0.15f, ParticleSystemRenderMode.Billboard);
            _powerBurst = CreateBurst("PS_PowerBurst", _additiveHdrMat, 30, 0.62f, 0.28f, 7.0f, 0.05f, ParticleSystemRenderMode.Billboard);
            _hitSparks = CreateBurst("PS_HitSparks", streakMat, 36, 0.46f, 0.14f, 10.5f, 1.35f, ParticleSystemRenderMode.Stretch);
            _dustPuffs = CreateBurst("PS_FootDust", _alphaSoftMat, 8, 0.34f, 0.32f, 1.9f, -0.08f, ParticleSystemRenderMode.Billboard);
            _confetti = CreateBurst("PS_Confetti", _additiveHdrMat, 52, 1.20f, 0.24f, 9.5f, 1.15f, ParticleSystemRenderMode.Billboard);
            _jetpackTrail = CreateBurst("PS_JetpackTrail", _additiveHdrMat, 12, 0.32f, 0.28f, 3.2f, 0.0f, ParticleSystemRenderMode.Billboard);
            _slideSparks = CreateBurst("PS_SlideSparks", streakMat, 16, 0.26f, 0.10f, 6.2f, 1.4f, ParticleSystemRenderMode.Stretch);

            _ambientMotes = CreateAmbientMotes(_additiveHdrMat);
            _nightRain = CreateNightRain(streakMat);
            _speedLines = CreateSpeedLines(streakMat);

            ApplyPalette(Palette.Current);
        }

        void Update()
        {
            if (_speedLines == null) return;
            var gm = GameManager.Instance;
            bool playing = gm != null && gm.State == GameState.Playing;
            var em = _speedLines.emission;
            em.rateOverTime = playing ? Mathf.Lerp(0f, 38f, Mathf.Clamp01((gm.SpeedRatio - 0.15f) * 1.4f)) : 0f;
        }

        public void ApplyPalette(ThemePalette pal)
        {
            // HDR intensity (> 1.0) so ACES + URP Bloom turn sparks, coins, and jetpack glow vivid!
            SetColor(_coinBurst, pal.HudCoin * 1.85f);
            SetColor(_powerBurst, pal.ParticleSpark * 2.15f);
            SetColor(_hitSparks, pal.UiAccent * 2.4f);
            SetColor(_dustPuffs, new Color(pal.ParticleDust.r, pal.ParticleDust.g, pal.ParticleDust.b, 0.52f));
            SetColor(_confetti, pal.UiPrimary * 1.75f);
            SetColor(_jetpackTrail, pal.PowerJetpack * 2.4f);
            SetColor(_slideSparks, (pal.Id == ThemeId.NeonVanguard ? pal.ParticleSpark : pal.HudCoin) * 2.2f);

            Color mote = pal.Id == ThemeId.NeonVanguard ? pal.UiSecondary * 1.45f : pal.SunColor * 0.95f;
            mote.a = pal.Id == ThemeId.NeonVanguard ? 0.42f : 0.26f;
            SetColor(_ambientMotes, mote);

            if (_nightRain != null)
            {
                var rem = _nightRain.emission;
                rem.enabled = pal.IsNightRain;
                rem.rateOverTime = pal.IsNightRain ? 130f : 0f;
                Color rc = pal.SkyHorizon * 1.35f;
                rc.a = 0.28f;
                SetColor(_nightRain, rc);
            }

            Color sl = (pal.Id == ThemeId.NeonVanguard ? pal.UiSecondary : Color.white) * 1.25f;
            sl.a = pal.Id == ThemeId.NeonVanguard ? 0.34f : 0.20f;
            SetColor(_speedLines, sl);
        }

        public void PlayCoinBurst(Vector3 pos) => EmitAt(_coinBurst, pos, 14);
        public void PlayPowerUpBurst(Vector3 pos) => EmitAt(_powerBurst, pos, 26);
        public void PlayHitSparks(Vector3 pos) => EmitAt(_hitSparks, pos, 32);
        public void PlayFootDust(Vector3 pos) => EmitAt(_dustPuffs, pos + Vector3.up * 0.08f, 5);
        public void PlayDoubleJumpBurst(Vector3 pos) => EmitAt(_powerBurst, pos + Vector3.up * 0.2f, 18);
        public void PlayMilestoneConfetti(Vector3 pos) => EmitAt(_confetti, pos + Vector3.up * 2.2f, 48);
        public void TickJetpackTrail(Vector3 pos) => EmitAt(_jetpackTrail, pos + new Vector3(0f, 0.85f, -0.30f), 3);

        public void TickSlideSparks(Vector3 pos)
        {
            _slideEmitTimer -= Time.deltaTime;
            if (_slideEmitTimer > 0f) return;
            _slideEmitTimer = 0.035f;
            EmitAt(_slideSparks, pos + new Vector3(0f, 0.08f, -0.18f), 2);
        }

        static void EmitAt(ParticleSystem ps, Vector3 pos, int count)
        {
            if (ps == null) return;
            ps.transform.position = pos;
            ps.Emit(count);
        }

        static void SetColor(ParticleSystem ps, Color col)
        {
            if (ps == null) return;
            var main = ps.main;
            main.startColor = col;
        }

        static Material MakeParticleMaterial(Shader sh, Texture2D tex, bool additive)
        {
            Shader useSh = additive ? sh : Shader.Find("Sprites/Default");
            if (useSh == null) useSh = sh;
            var mat = new Material(useSh);
            mat.mainTexture = tex;
            mat.enableInstancing = true;
            if (mat.HasProperty("_BaseMap")) mat.SetTexture("_BaseMap", tex);
            if (mat.HasProperty("_BaseColor")) mat.SetColor("_BaseColor", Color.white);
            if (additive)
            {
                if (mat.HasProperty("_Surface")) mat.SetFloat("_Surface", 1f); // Transparent
                if (mat.HasProperty("_Blend")) mat.SetFloat("_Blend", 2f); // Additive
                if (mat.HasProperty("_AlphaClip")) mat.SetFloat("_AlphaClip", 0f);
                if (mat.HasProperty("_SrcBlend")) mat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
                if (mat.HasProperty("_DstBlend")) mat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.One);
                if (mat.HasProperty("_ZWrite")) mat.SetInt("_ZWrite", 0);
                mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            }
            mat.renderQueue = 3000;
            return mat;
        }

        ParticleSystem CreateBurst(string name, Material mat, int maxP, float life, float size, float speed, float grav, ParticleSystemRenderMode mode)
        {
            var go = new GameObject(name);
            go.transform.SetParent(transform, false);
            var ps = go.AddComponent<ParticleSystem>();
            ps.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);

            var main = ps.main;
            main.loop = false;
            main.playOnAwake = false;
            main.maxParticles = Mathf.Max(96, maxP * 6);
            main.startLifetime = new ParticleSystem.MinMaxCurve(life * 0.65f, life);
            main.startSize = new ParticleSystem.MinMaxCurve(size * 0.65f, size * 1.15f);
            main.startSpeed = new ParticleSystem.MinMaxCurve(speed * 0.55f, speed);
            main.gravityModifier = grav;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var em = ps.emission;
            em.enabled = false;

            var sh = ps.shape;
            sh.enabled = true;
            sh.shapeType = ParticleSystemShapeType.Sphere;
            sh.radius = 0.25f;

            var sol = ps.sizeOverLifetime;
            sol.enabled = true;
            sol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, 1f), new Keyframe(1f, 0f)));

            var rend = go.GetComponent<ParticleSystemRenderer>();
            rend.sharedMaterial = mat;
            rend.renderMode = mode;
            rend.enableGPUInstancing = true;
            if (mode == ParticleSystemRenderMode.Stretch)
            {
                rend.lengthScale = 2.4f;
                rend.velocityScale = 0.14f;
            }
            rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return ps;
        }

        ParticleSystem CreateAmbientMotes(Material mat)
        {
            var go = new GameObject("PS_AmbientMotes");
            go.transform.SetParent(transform, false);
            go.transform.position = new Vector3(0f, 3.6f, 20f);
            var ps = go.AddComponent<ParticleSystem>();

            var main = ps.main;
            main.loop = true;
            main.playOnAwake = true;
            main.maxParticles = 96;
            main.startLifetime = 2.8f;
            main.startSize = new ParticleSystem.MinMaxCurve(0.08f, 0.20f);
            main.startSpeed = 0f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var em = ps.emission;
            em.rateOverTime = 24f;

            var sh = ps.shape;
            sh.enabled = true;
            sh.shapeType = ParticleSystemShapeType.Box;
            sh.scale = new Vector3(16f, 6.5f, 32f);

            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(-0.25f, 0.25f);
            vel.y = new ParticleSystem.MinMaxCurve(-0.25f, 0.15f);
            vel.z = new ParticleSystem.MinMaxCurve(-8.8f, -7.2f);

            var rend = go.GetComponent<ParticleSystemRenderer>();
            rend.sharedMaterial = mat;
            rend.enableGPUInstancing = true;
            rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return ps;
        }

        ParticleSystem CreateNightRain(Material streakMat)
        {
            var go = new GameObject("PS_NightRain");
            go.transform.SetParent(transform, false);
            go.transform.position = new Vector3(0f, 9.5f, 16f);
            var ps = go.AddComponent<ParticleSystem>();

            var main = ps.main;
            main.loop = true;
            main.playOnAwake = true;
            main.maxParticles = 240;
            main.startLifetime = 0.72f;
            main.startSize = new ParticleSystem.MinMaxCurve(0.04f, 0.07f);
            main.startSpeed = 0f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var em = ps.emission;
            em.enabled = false;
            em.rateOverTime = 0f;

            var sh = ps.shape;
            sh.enabled = true;
            sh.shapeType = ParticleSystemShapeType.Box;
            sh.scale = new Vector3(18f, 1.5f, 36f);

            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(-0.8f);
            vel.y = new ParticleSystem.MinMaxCurve(-18f);
            vel.z = new ParticleSystem.MinMaxCurve(-10f);

            var rend = go.GetComponent<ParticleSystemRenderer>();
            rend.sharedMaterial = streakMat;
            rend.renderMode = ParticleSystemRenderMode.Stretch;
            rend.lengthScale = 5.2f;
            rend.velocityScale = 0.08f;
            rend.enableGPUInstancing = true;
            rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return ps;
        }

        ParticleSystem CreateSpeedLines(Material streakMat)
        {
            var go = new GameObject("PS_SpeedLines");
            go.transform.SetParent(transform, false);
            go.transform.position = new Vector3(0f, 3.0f, 22f);
            var ps = go.AddComponent<ParticleSystem>();

            var main = ps.main;
            main.loop = true;
            main.playOnAwake = true;
            main.maxParticles = 80;
            main.startLifetime = 0.55f;
            main.startSize = new ParticleSystem.MinMaxCurve(0.04f, 0.08f);
            main.startSpeed = 0f;
            main.simulationSpace = ParticleSystemSimulationSpace.World;

            var em = ps.emission;
            em.rateOverTime = 0f;

            var sh = ps.shape;
            sh.enabled = true;
            sh.shapeType = ParticleSystemShapeType.Box;
            sh.scale = new Vector3(14f, 6f, 4f);

            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(0f);
            vel.y = new ParticleSystem.MinMaxCurve(0f);
            vel.z = new ParticleSystem.MinMaxCurve(-46f);

            var rend = go.GetComponent<ParticleSystemRenderer>();
            rend.sharedMaterial = streakMat;
            rend.renderMode = ParticleSystemRenderMode.Stretch;
            rend.lengthScale = 8.5f;
            rend.velocityScale = 0.14f;
            rend.enableGPUInstancing = true;
            rend.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            return ps;
        }

        static Texture2D CreateSoftCircleTexture(int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            tex.wrapMode = TextureWrapMode.Clamp;
            float half = (size - 1) * 0.5f;
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float dx = (x - half) / half;
                    float dy = (y - half) / half;
                    float r = Mathf.Clamp01(Mathf.Sqrt(dx * dx + dy * dy));
                    float a = Mathf.Pow(1f - r, 2.0f);
                    tex.SetPixel(x, y, new Color(1f, 1f, 1f, a));
                }
            }
            tex.Apply();
            return tex;
        }

        static Texture2D CreateStreakTexture(int w, int h)
        {
            var tex = new Texture2D(w, h, TextureFormat.RGBA32, false);
            tex.wrapMode = TextureWrapMode.Clamp;
            for (int y = 0; y < h; y++)
            {
                float ny = (y / (float)(h - 1)) * 2f - 1f;
                float ay = Mathf.Clamp01(1f - ny * ny);
                for (int x = 0; x < w; x++)
                {
                    float nx = (x / (float)(w - 1)) * 2f - 1f;
                    float ax = Mathf.Pow(Mathf.Clamp01(1f - Mathf.Abs(nx)), 1.6f);
                    tex.SetPixel(x, y, new Color(1f, 1f, 1f, ax * ay));
                }
            }
            tex.Apply();
            return tex;
        }
    }
}
