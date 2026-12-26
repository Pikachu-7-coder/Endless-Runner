using System;
using System.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace EndlessRunner
{
    public enum GameState
    {
        Title,
        Playing,
        Paused,
        GameOver
    }

    /// <summary>
    /// Single owner of run state, progression, power-up timers, theme/character selection,
    /// lighting mood updates, hit-stop, and PlayerPrefs persistence.
    /// </summary>
    public class GameManager : MonoBehaviour
    {
        public static GameManager Instance { get; private set; }

        [Header("Configuration & Catalog")]
        public GameConfig config;
        public CharacterDef[] characters;
        public string defaultCharacterId = "template";
        public bool rememberLastCharacter = false;

        [Header("Scene References")]
        public RunnerController player;
        public WorldSpawner worldSpawner;
        public CameraRigController cameraRig;
        public AudioManager audioManager;
        public VfxManager vfxManager;
        public GameHUD hud;
        public Light sunLight;
        public Volume globalVolume;
        public Material skyboxMaterial;
        public Renderer horizonGround;
        public ReflectionProbe iblProbe;
        public PlanarReflectionController planarReflection;
        public Renderer[] horizonMistPlanes;

        public GameState State { get; private set; } = GameState.Title;
        public int ActiveCharacterIndex { get; private set; }
        public CharacterDef ActiveCharacter =>
            (characters != null && characters.Length > 0)
                ? characters[Mathf.Clamp(ActiveCharacterIndex, 0, characters.Length - 1)]
                : null;

        public float Distance { get; private set; }
        public int Coins { get; private set; }
        public int TotalCoins { get; private set; }
        public int BestScore { get; private set; }
        public int Score => Mathf.FloorToInt(Distance) + Coins * 10;
        public bool NewBestThisRun { get; private set; }

        public float CurrentSpeed { get; private set; }
        public float SpeedRatio => config != null
            ? Mathf.InverseLerp(config.baseSpeed, config.maxSpeed, CurrentSpeed)
            : 0f;

        public float MagnetRemaining { get; private set; }
        public float JetpackRemaining { get; private set; }
        public float MultiplierRemaining { get; private set; }
        public int ScoreMultiplier => MultiplierRemaining > 0f ? 2 : 1;

        public bool IsMagnetActive => MagnetRemaining > 0f;
        public bool IsJetpackActive => JetpackRemaining > 0f;

        public event Action<GameState> StateChanged;
        public event Action<ThemePalette> ThemeChanged;
        public event Action<int> MilestoneReached;
        public event Action<string, Vector3, Color> FloatingTextRequested;

        const string PrefBest = "er_best_score";
        const string PrefCoins = "er_total_coins";
        const string PrefChar = "er_character_idx";
        const string PrefMusic = "er_music_vol";
        const string PrefSfx = "er_sfx_vol";

        int _nextMilestone = 250;
        float _hitStopTimer;
        bool _dying;
        Coroutine _deathRoutine;

        void Awake()
        {
            if (Instance != null && Instance != this)
            {
                Destroy(gameObject);
                return;
            }
            Instance = this;
            QualitySettings.vSyncCount = 0;
            int hz = Mathf.RoundToInt((float)Screen.currentResolution.refreshRateRatio.value);
            Application.targetFrameRate = Mathf.Clamp(hz > 0 ? hz : 60, 60, 90);
            Time.maximumDeltaTime = 0.05f;
            Screen.sleepTimeout = SleepTimeout.NeverSleep;
            Screen.orientation = ScreenOrientation.Portrait; // Portrait mobile lock (60-90 fps smooth)

            BestScore = PlayerPrefs.GetInt(PrefBest, 0);
            TotalCoins = PlayerPrefs.GetInt(PrefCoins, 0);
            int defaultIdx = ResolveDefaultCharacterIndex();
            ActiveCharacterIndex = rememberLastCharacter
                ? PlayerPrefs.GetInt(PrefChar, defaultIdx)
                : defaultIdx;
            if (characters != null && characters.Length > 0)
                ActiveCharacterIndex = Mathf.Clamp(ActiveCharacterIndex, 0, characters.Length - 1);

            if (audioManager != null)
            {
                audioManager.MusicVolume = PlayerPrefs.GetFloat(PrefMusic, 0.55f);
                audioManager.SfxVolume = PlayerPrefs.GetFloat(PrefSfx, 0.85f);
            }
        }

        void Start()
        {
            ApplyActiveCharacterAndTheme(false);
            CurrentSpeed = config != null ? config.baseSpeed : 12f;
            if (worldSpawner != null) worldSpawner.ResetWorld(true);
            if (player != null) player.ResetToTitle();
            SetState(GameState.Title);
        }

        void Update()
        {
            if (_hitStopTimer > 0f)
            {
                _hitStopTimer -= Time.unscaledDeltaTime;
                if (_hitStopTimer <= 0f && State == GameState.Playing)
                    Time.timeScale = 1f;
            }

            if (State != GameState.Playing || _dying) return;

            float dt = Time.deltaTime;
            CharacterDef ch = ActiveCharacter;
            float baseSpd = config.baseSpeed + (ch != null ? ch.baseSpeedBonus : 0f);
            float maxSpd = config.maxSpeed + (ch != null ? ch.maxSpeedBonus : 0f);

            float ramp = (Distance / 100f) * config.speedIncreasePer100m;
            CurrentSpeed = Mathf.Min(maxSpd, baseSpd + ramp);
            if (IsJetpackActive)
                CurrentSpeed = Mathf.Min(maxSpd + 4f, CurrentSpeed * 1.25f);

            Distance += CurrentSpeed * dt;

            if (MagnetRemaining > 0f) MagnetRemaining = Mathf.Max(0f, MagnetRemaining - dt);
            if (JetpackRemaining > 0f) JetpackRemaining = Mathf.Max(0f, JetpackRemaining - dt);
            if (MultiplierRemaining > 0f) MultiplierRemaining = Mathf.Max(0f, MultiplierRemaining - dt);

            if (Distance >= _nextMilestone)
            {
                int reached = _nextMilestone;
                _nextMilestone += 250;
                audioManager?.PlayMilestone();
                vfxManager?.PlayMilestoneConfetti(player != null ? player.transform.position : Vector3.zero);
                MilestoneReached?.Invoke(reached);
            }
        }

        public void StartRun()
        {
            if (_deathRoutine != null)
            {
                StopCoroutine(_deathRoutine);
                _deathRoutine = null;
            }
            _dying = false;
            Time.timeScale = 1f;
            Distance = 0f;
            Coins = 0;
            NewBestThisRun = false;
            MagnetRemaining = 0f;
            JetpackRemaining = 0f;
            MultiplierRemaining = 0f;
            _nextMilestone = 250;

            CharacterDef ch = ActiveCharacter;
            CurrentSpeed = config.baseSpeed + (ch != null ? ch.baseSpeedBonus : 0f);

            if (worldSpawner != null) worldSpawner.ResetWorld(false);
            if (player != null) player.ResetForRun();
            audioManager?.PlayUiClick();
            SetState(GameState.Playing);
        }

        public void TogglePause()
        {
            if (State == GameState.Playing && !_dying)
            {
                Time.timeScale = 0f;
                audioManager?.PlayUiClick();
                SetState(GameState.Paused);
            }
            else if (State == GameState.Paused)
            {
                Time.timeScale = 1f;
                audioManager?.PlayUiClick();
                SetState(GameState.Playing);
            }
        }

        public void ReturnToTitle()
        {
            if (_deathRoutine != null)
            {
                StopCoroutine(_deathRoutine);
                _deathRoutine = null;
            }
            _dying = false;
            Time.timeScale = 1f;
            MagnetRemaining = 0f;
            JetpackRemaining = 0f;
            MultiplierRemaining = 0f;
            if (worldSpawner != null) worldSpawner.ResetWorld(true);
            if (player != null) player.ResetToTitle();
            audioManager?.PlayUiClick();
            SetState(GameState.Title);
        }

        public void CycleCharacter()
        {
            if (characters == null || characters.Length == 0) return;
            ActiveCharacterIndex = (ActiveCharacterIndex + 1) % characters.Length;
            PlayerPrefs.SetInt(PrefChar, ActiveCharacterIndex);
            PlayerPrefs.Save();
            ApplyActiveCharacterAndTheme(true);
            audioManager?.PlayUiClick();
        }

        public void SelectCharacter(int index)
        {
            if (characters == null || index < 0 || index >= characters.Length) return;
            if (index == ActiveCharacterIndex) return;
            ActiveCharacterIndex = index;
            PlayerPrefs.SetInt(PrefChar, ActiveCharacterIndex);
            PlayerPrefs.Save();
            ApplyActiveCharacterAndTheme(true);
            audioManager?.PlayUiClick();
        }

        public void ApplyActiveCharacterAndTheme(bool flash)
        {
            CharacterDef ch = ActiveCharacter;
            ThemeId tid = ch != null ? ch.themeId : ThemeId.CitySprint;
            Palette.SetActive(tid);
            ThemePalette pal = Palette.Current;

            if (player != null && ch != null)
                player.SetCharacter(ch);

            if (worldSpawner != null && ch != null && ch.atlasMaterial != null)
                worldSpawner.ApplyThemeMaterial(ch.atlasMaterial);

            ApplyLightingMood(pal);
            vfxManager?.ApplyPalette(pal);
            ThemeChanged?.Invoke(pal);
        }

        void ApplyLightingMood(ThemePalette pal)
        {
            if (sunLight != null)
            {
                sunLight.color = pal.SunColor;
                sunLight.intensity = pal.SunIntensity;
                sunLight.transform.rotation = Quaternion.Euler(pal.SunEuler);
                sunLight.shadows = LightShadows.Soft;
                sunLight.shadowStrength = pal.Id == ThemeId.NeonVanguard ? 0.72f : 0.80f;
            }

            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = pal.AmbientSky;
            RenderSettings.ambientEquatorColor = pal.AmbientEquator;
            RenderSettings.ambientGroundColor = pal.AmbientGround;
            RenderSettings.reflectionIntensity = pal.ReflectionIntensity;

            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = pal.FogColor;
            RenderSettings.fogDensity = pal.FogDensity;

            if (skyboxMaterial != null)
            {
                if (skyboxMaterial.HasProperty("_SkyTint")) skyboxMaterial.SetColor("_SkyTint", pal.SkyTop);
                if (skyboxMaterial.HasProperty("_GroundColor")) skyboxMaterial.SetColor("_GroundColor", pal.SkyGround);
                if (skyboxMaterial.HasProperty("_AtmosphereThickness"))
                    skyboxMaterial.SetFloat("_AtmosphereThickness", pal.Id == ThemeId.NeonVanguard ? 0.35f : 0.62f);
                if (skyboxMaterial.HasProperty("_Exposure"))
                    skyboxMaterial.SetFloat("_Exposure", pal.Id == ThemeId.NeonVanguard ? 0.58f : 1.12f);
                RenderSettings.skybox = skyboxMaterial;
            }

            if (horizonGround != null && horizonGround.sharedMaterial != null)
                horizonGround.sharedMaterial.SetColor("_BaseColor", pal.SkyGround);

            if (horizonMistPlanes != null)
            {
                foreach (var mp in horizonMistPlanes)
                {
                    if (mp != null && mp.sharedMaterial != null)
                        mp.sharedMaterial.SetColor("_BaseColor", pal.HorizonMistColor);
                }
            }

            CharacterDef ch = ActiveCharacter;
            if (ch != null && ch.atlasMaterial != null)
                ch.atlasMaterial.SetColor("_EmissionColor", Color.white * pal.EmissiveGain);

            planarReflection?.ApplyPalette(pal);

            if (Camera.main != null)
                Camera.main.backgroundColor = pal.SkyHorizon;

            if (globalVolume != null)
            {
                VolumeProfile vp = globalVolume.profile != null ? globalVolume.profile : globalVolume.sharedProfile;
                if (vp != null)
                {
                    if (vp.TryGet(out Tonemapping tm))
                    {
                        tm.mode.overrideState = true;
                        tm.mode.value = TonemappingMode.ACES;
                    }
                    if (vp.TryGet(out Bloom bloom))
                    {
                        bloom.intensity.overrideState = true;
                        bloom.intensity.value = pal.BloomIntensity;
                        bloom.threshold.overrideState = true;
                        bloom.threshold.value = pal.BloomThreshold;
                        bloom.scatter.overrideState = true;
                        bloom.scatter.value = pal.BloomScatter;
                        bloom.highQualityFiltering.overrideState = true;
                        bloom.highQualityFiltering.value = true;
                    }
                    if (vp.TryGet(out Vignette vig))
                    {
                        vig.intensity.overrideState = true;
                        vig.intensity.value = pal.VignetteIntensity;
                    }
                    if (vp.TryGet(out ColorAdjustments ca))
                    {
                        ca.saturation.overrideState = true;
                        ca.saturation.value = pal.Saturation;
                        ca.contrast.overrideState = true;
                        ca.contrast.value = pal.Contrast;
                        ca.postExposure.overrideState = true;
                        ca.postExposure.value = pal.PostExposure;
                    }
                    if (vp.TryGet(out SplitToning st))
                    {
                        st.shadows.overrideState = true;
                        st.shadows.value = pal.SplitShadow;
                        st.highlights.overrideState = true;
                        st.highlights.value = pal.SplitHighlight;
                        st.balance.overrideState = true;
                        st.balance.value = 10f;
                    }
                }
            }

            // Re-render real-time IBL ReflectionProbe so metals/windows/visors mirror the active theme!
            if (iblProbe != null)
                iblProbe.RenderProbe();
        }

        public void CollectCoin(Vector3 worldPos)
        {
            int gained = ScoreMultiplier;
            Coins += gained;
            TotalCoins += gained;
            audioManager?.PlayPickupCoin();
            vfxManager?.PlayCoinBurst(worldPos);
            player?.TriggerPickupPop();
            FloatingTextRequested?.Invoke($"+{gained * 10}", worldPos, Palette.Current.HudCoin);
        }

        public void CollectPowerUp(PickupKind kind, Vector3 worldPos)
        {
            CharacterDef ch = ActiveCharacter;
            switch (kind)
            {
                case PickupKind.Magnet:
                    MagnetRemaining = config.magnetDuration + (ch != null ? ch.magnetDurationBonus : 0f);
                    FloatingTextRequested?.Invoke("MAGNET!", worldPos, Palette.Current.PowerMagnet);
                    break;
                case PickupKind.Jetpack:
                    JetpackRemaining = config.jetpackDuration;
                    player?.EnterJetpack();
                    FloatingTextRequested?.Invoke("JETPACK!", worldPos, Palette.Current.PowerJetpack);
                    break;
                case PickupKind.ScoreMultiplier:
                    MultiplierRemaining = config.multiplierDuration;
                    FloatingTextRequested?.Invoke("2X SCORE!", worldPos, Palette.Current.PowerMultiplier);
                    break;
            }
            audioManager?.PlayPowerUp();
            vfxManager?.PlayPowerUpBurst(worldPos);
            player?.TriggerPickupPop();
        }

        public void NotifyObstacleHit(ObstacleKind kind, Vector3 hitPos)
        {
            if (State != GameState.Playing || _dying || IsJetpackActive) return;

            _dying = true;
            cameraRig?.Shake(1.1f);
            audioManager?.PlayHit();
            vfxManager?.PlayHitSparks(hitPos);
            _hitStopTimer = 0.065f;
            Time.timeScale = 0.05f;

            _deathRoutine = StartCoroutine(DeathSequence());
        }

        IEnumerator DeathSequence()
        {
            yield return new WaitForSecondsRealtime(0.08f);
            Time.timeScale = 1f;
            player?.PlayDeath();

            if (Score > BestScore)
            {
                BestScore = Score;
                NewBestThisRun = true;
                PlayerPrefs.SetInt(PrefBest, BestScore);
            }
            PlayerPrefs.SetInt(PrefCoins, TotalCoins);
            PlayerPrefs.Save();

            yield return new WaitForSecondsRealtime(0.85f);
            _dying = false;
            _deathRoutine = null;
            SetState(GameState.GameOver);
        }

        public void SetMusicVolume(float v)
        {
            v = Mathf.Clamp01(v);
            if (audioManager != null) audioManager.MusicVolume = v;
            PlayerPrefs.SetFloat(PrefMusic, v);
        }

        public void SetSfxVolume(float v)
        {
            v = Mathf.Clamp01(v);
            if (audioManager != null) audioManager.SfxVolume = v;
            PlayerPrefs.SetFloat(PrefSfx, v);
        }

        int ResolveDefaultCharacterIndex()
        {
            if (characters == null || characters.Length == 0) return 0;
            for (int i = 0; i < characters.Length; i++)
            {
                if (characters[i] != null &&
                    string.Equals(characters[i].characterId, defaultCharacterId, StringComparison.OrdinalIgnoreCase))
                    return i;
            }
            return 0;
        }

        public void SetState(GameState next)
        {
            State = next;
            StateChanged?.Invoke(next);
        }
    }
}
