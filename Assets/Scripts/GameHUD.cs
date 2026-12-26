using System.Collections;
using System.Collections.Generic;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace EndlessRunner
{
    /// <summary>
    /// Sleek, compact mobile portrait runner UI/UX built with procedural 9-sliced rounded pills
    /// and TextMeshPro on a ScreenSpaceCamera canvas. Small footprint, high contrast, zero clutter,
    /// leaving the runner, lanes, oncoming trains, and skyline wide open.
    /// </summary>
    public class GameHUD : MonoBehaviour
    {
        [Header("Canvas")]
        public Canvas rootCanvas;
        public float planeDistance = 1.0f;

        RectTransform _canvasRt;
        Sprite _pillSprite;
        Sprite _cardSprite;
        Sprite _circleSprite;

        // Screens
        GameObject _titlePanel;
        GameObject _hudPanel;
        GameObject _pausePanel;
        GameObject _settingsPanel;
        GameObject _gameOverPanel;

        // Theme-recolored references
        readonly List<Image> _primaryBtns = new List<Image>();
        readonly List<Image> _accentBtns = new List<Image>();
        readonly List<Image> _panelCards = new List<Image>();
        readonly List<Image> _hudPills = new List<Image>();
        readonly List<Image> _scrims = new List<Image>();
        readonly List<TextMeshProUGUI> _mainTexts = new List<TextMeshProUGUI>();
        readonly List<TextMeshProUGUI> _mutedTexts = new List<TextMeshProUGUI>();

        // Title
        TextMeshProUGUI _titleText;
        TextMeshProUGUI _subtitleText;
        TextMeshProUGUI _promptText;
        TextMeshProUGUI _titleBestText;
        TextMeshProUGUI _charBadgeText;

        // HUD
        TextMeshProUGUI _scoreText;
        TextMeshProUGUI _coinsText;
        TextMeshProUGUI _speedText;
        TextMeshProUGUI _distText;
        TextMeshProUGUI _hudCharBtnText;
        Image _coinDot;
        GameObject _powerBarGroup;
        Image _magnetFill;
        Image _jetpackFill;
        Image _multFill;
        GameObject _magnetRow;
        GameObject _jetpackRow;
        GameObject _multRow;

        // Milestone & flash & transition
        TextMeshProUGUI _milestoneText;
        RectTransform _milestoneRt;
        Image _flashOverlay;
        Image _fadeOverlay;
        RectTransform _floatingLayer;

        // Game Over
        TextMeshProUGUI _goScoreText;
        TextMeshProUGUI _goCoinsText;
        TextMeshProUGUI _goDistText;
        TextMeshProUGUI _goBestText;
        TextMeshProUGUI _goNewBestBadge;

        // Settings
        Slider _musicSlider;
        Slider _sfxSlider;
        TextMeshProUGUI _settingsCharLabel;
        GameState _returnFromSettings = GameState.Title;

        float _displayedScore;
        Coroutine _milestoneRoutine;
        Coroutine _fadeRoutine;
        Coroutine _flashRoutine;

        public void BuildShell(Camera targetCam)
        {
            if (rootCanvas == null)
            {
                rootCanvas = gameObject.GetComponent<Canvas>();
                if (rootCanvas == null) rootCanvas = gameObject.AddComponent<Canvas>();
            }
            rootCanvas.renderMode = RenderMode.ScreenSpaceCamera;
            rootCanvas.worldCamera = targetCam;
            rootCanvas.planeDistance = planeDistance;
            rootCanvas.sortingOrder = 50;

            var scaler = gameObject.GetComponent<CanvasScaler>() ?? gameObject.AddComponent<CanvasScaler>();
            scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
            scaler.referenceResolution = new Vector2(720f, 1280f);
            scaler.matchWidthOrHeight = 0.0f;

            if (gameObject.GetComponent<GraphicRaycaster>() == null)
                gameObject.AddComponent<GraphicRaycaster>();

            _canvasRt = rootCanvas.GetComponent<RectTransform>();
            _pillSprite = CreateRoundedSprite(48, 22);
            _cardSprite = CreateRoundedSprite(48, 16);
            _circleSprite = CreateRoundedSprite(32, 15);

            for (int i = transform.childCount - 1; i >= 0; i--)
                Destroy(transform.GetChild(i).gameObject);

            _primaryBtns.Clear();
            _accentBtns.Clear();
            _panelCards.Clear();
            _hudPills.Clear();
            _scrims.Clear();
            _mainTexts.Clear();
            _mutedTexts.Clear();

            // Device safe area (notches / rounded corners / home indicator bar)
            RectTransform safeRt = CreateRect("SafeArea", _canvasRt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero);
            Rect sa = Screen.safeArea;
            if (Screen.width > 0 && Screen.height > 0)
            {
                safeRt.anchorMin = new Vector2(sa.xMin / Screen.width, sa.yMin / Screen.height);
                safeRt.anchorMax = new Vector2(sa.xMax / Screen.width, sa.yMax / Screen.height);
            }
            _canvasRt = safeRt;

            _floatingLayer = CreateRect("FloatingLayer", _canvasRt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero);

            BuildTitlePanel();
            BuildHudPanel();
            BuildPausePanel();
            BuildSettingsPanel();
            BuildGameOverPanel();
            _canvasRt = rootCanvas.GetComponent<RectTransform>();
            BuildOverlays();

            ApplyPalette(Palette.Current);
        }

        void Start()
        {
            if (rootCanvas == null || _titlePanel == null || _pillSprite == null)
                BuildShell(Camera.main);

            var gm = GameManager.Instance;
            if (gm != null)
            {
                gm.StateChanged += HandleStateChanged;
                gm.ThemeChanged += ApplyPalette;
                gm.MilestoneReached += ShowMilestone;
                gm.FloatingTextRequested += SpawnFloatingText;
                HandleStateChanged(gm.State);
                ApplyPalette(Palette.Current);
            }
        }

        void OnDestroy()
        {
            var gm = GameManager.Instance;
            if (gm != null)
            {
                gm.StateChanged -= HandleStateChanged;
                gm.ThemeChanged -= ApplyPalette;
                gm.MilestoneReached -= ShowMilestone;
                gm.FloatingTextRequested -= SpawnFloatingText;
            }
        }

        void Update()
        {
            var gm = GameManager.Instance;
            if (gm == null) return;

            if (gm.State == GameState.Title)
            {
                if (_promptText != null)
                {
                    Color c = _promptText.color;
                    c.a = Mathf.Lerp(0.48f, 0.96f, (Mathf.Sin(Time.unscaledTime * 3.2f) + 1f) * 0.5f);
                    _promptText.color = c;
                }
                var kb = Keyboard.current;
                if (kb != null && (kb.spaceKey.wasPressedThisFrame || kb.enterKey.wasPressedThisFrame))
                    gm.StartRun();
                else if (kb != null && (kb.cKey.wasPressedThisFrame || kb.tabKey.wasPressedThisFrame))
                    gm.CycleCharacter();
            }

            if (gm.State == GameState.Playing || gm.State == GameState.Paused)
            {
                _displayedScore = Mathf.MoveTowards(_displayedScore, gm.Score, Mathf.Max(80f, (gm.Score - _displayedScore) * 8f) * Time.unscaledDeltaTime);
                if (_scoreText != null) _scoreText.text = Mathf.RoundToInt(_displayedScore).ToString("N0");
                if (_coinsText != null) _coinsText.text = gm.Coins.ToString("N0");
                if (_distText != null) _distText.text = $"{Mathf.FloorToInt(gm.Distance)}m";
                if (_speedText != null) _speedText.text = $"{gm.CurrentSpeed:0.0} m/s";

                UpdatePowerRow(_magnetRow, _magnetFill, gm.MagnetRemaining, gm.config.magnetDuration + (gm.ActiveCharacter?.magnetDurationBonus ?? 0f));
                UpdatePowerRow(_jetpackRow, _jetpackFill, gm.JetpackRemaining, gm.config.jetpackDuration);
                UpdatePowerRow(_multRow, _multFill, gm.MultiplierRemaining, gm.config.multiplierDuration);
            }
        }

        static void UpdatePowerRow(GameObject row, Image fill, float remaining, float duration)
        {
            if (row == null || fill == null) return;
            bool show = remaining > 0.01f;
            if (row.activeSelf != show) row.SetActive(show);
            if (show) fill.fillAmount = Mathf.Clamp01(remaining / Mathf.Max(0.1f, duration));
        }

        void HandleStateChanged(GameState state)
        {
            if (_titlePanel == null) return;
            _titlePanel.SetActive(state == GameState.Title);
            _hudPanel.SetActive(state == GameState.Playing);
            _pausePanel.SetActive(state == GameState.Paused);
            _settingsPanel.SetActive(false);
            _gameOverPanel.SetActive(state == GameState.GameOver);

            var gm = GameManager.Instance;
            if (state == GameState.Title && gm != null)
            {
                _displayedScore = 0f;
                if (_titleBestText != null)
                    _titleBestText.text = $"BEST {gm.BestScore:N0}  ·  {gm.TotalCoins:N0}";
            }
            if (state == GameState.Playing)
            {
                _displayedScore = gm != null ? gm.Score : 0f;
            }
            if (state == GameState.GameOver && gm != null)
            {
                if (_goScoreText != null) _goScoreText.text = gm.Score.ToString("N0");
                if (_goCoinsText != null) _goCoinsText.text = gm.Coins.ToString("N0");
                if (_goDistText != null) _goDistText.text = $"{Mathf.FloorToInt(gm.Distance)} m";
                if (_goBestText != null) _goBestText.text = gm.BestScore.ToString("N0");
                if (_goNewBestBadge != null) _goNewBestBadge.gameObject.SetActive(gm.NewBestThisRun);
                TriggerFlash(Palette.Current.UiAccent, 0.36f, 0.22f);
            }

            TriggerFadeIn(0.20f);
        }

        public void ApplyPalette(ThemePalette pal)
        {
            if (_titleText == null) return;

            _titleText.text = pal.GameTitle;
            _titleText.color = pal.UiAccent;
            _subtitleText.text = pal.Subtitle;
            _subtitleText.color = pal.UiSecondary;
            _promptText.color = pal.UiText;

            var gm = GameManager.Instance;
            string charLabel = gm?.ActiveCharacter != null ? gm.ActiveCharacter.displayName.ToUpperInvariant() : pal.DisplayName;
            if (_charBadgeText != null) _charBadgeText.text = charLabel;
            if (_hudCharBtnText != null) _hudCharBtnText.text = charLabel;
            if (_settingsCharLabel != null) _settingsCharLabel.text = $"HERO: {charLabel}";

            Color accentInk = (pal.UiAccent.r * 0.299f + pal.UiAccent.g * 0.587f + pal.UiAccent.b * 0.114f) > 0.58f
                ? Palette.Hex("#0F172A")
                : pal.UiText;

            Color pillBg = pal.UiPanelBg;
            pillBg.a = 0.72f; // Translucent sleek mobile pill!

            foreach (var img in _primaryBtns) if (img != null) img.color = pal.UiPrimary;
            foreach (var img in _accentBtns)
            {
                if (img == null) continue;
                img.color = pal.UiAccent;
                var bt = img.GetComponentInChildren<TextMeshProUGUI>();
                if (bt != null) bt.color = accentInk;
            }
            foreach (var img in _panelCards) if (img != null) img.color = pal.UiPanelBg;
            foreach (var img in _hudPills) if (img != null) img.color = pillBg;
            foreach (var img in _scrims) if (img != null) img.color = pal.UiScrim;
            foreach (var t in _mainTexts)
            {
                if (t == null) continue;
                var parentImg = t.transform.parent != null ? t.transform.parent.GetComponent<Image>() : null;
                if (parentImg != null && _accentBtns.Contains(parentImg)) t.color = accentInk;
                else t.color = pal.UiText;
            }
            foreach (var t in _mutedTexts) if (t != null) t.color = pal.UiTextMuted;

            if (_coinsText != null) _coinsText.color = pal.HudCoin;
            if (_coinDot != null) _coinDot.color = pal.HudCoin;
            if (_magnetFill != null) _magnetFill.color = pal.PowerMagnet;
            if (_jetpackFill != null) _jetpackFill.color = pal.PowerJetpack;
            if (_multFill != null) _multFill.color = pal.PowerMultiplier;
            SetPowerLabelContrast(_magnetRow, pal.PowerMagnet, pal.UiText);
            SetPowerLabelContrast(_jetpackRow, pal.PowerJetpack, pal.UiText);
            SetPowerLabelContrast(_multRow, pal.PowerMultiplier, pal.UiText);
        }

        static void SetPowerLabelContrast(GameObject row, Color fillCol, Color defaultText)
        {
            if (row == null) return;
            var lbl = row.GetComponentInChildren<TextMeshProUGUI>();
            if (lbl == null) return;
            float lum = fillCol.r * 0.299f + fillCol.g * 0.587f + fillCol.b * 0.114f;
            lbl.color = lum > 0.60f ? Palette.Hex("#0F172A") : defaultText;
        }

        void BuildTitlePanel()
        {
            _titlePanel = new GameObject("TitlePanel", typeof(RectTransform));
            var rt = _titlePanel.GetComponent<RectTransform>();
            rt.SetParent(_canvasRt, false);
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one;
            rt.offsetMin = Vector2.zero; rt.offsetMax = Vector2.zero;

            // Top-left micro stats pill (BEST · COINS)
            var bestPill = CreatePill("BestPill", rt, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(116f, -44f), new Vector2(196f, 36f));
            _titleBestText = CreateTMP("BestBadge", bestPill.rectTransform, "BEST 0  ·  0", 14, FontStyles.Bold, TextAlignmentOptions.Center,
                Vector2.zero, new Vector2(180f, 28f));
            _mainTexts.Add(_titleBestText);

            // Top-right micro settings pill
            var setBtn = CreatePillButton("SettingsBtn", rt, "SET", new Vector2(1f, 1f), new Vector2(-56f, -44f), new Vector2(72f, 36f), false,
                () => OpenSettings(GameState.Title));
            setBtn.GetComponentInChildren<TextMeshProUGUI>().fontSize = 14;

            // Compact floating header tucked cleanly in upper sky (no bulky screen-blocking card!)
            var topPill = CreatePill("TitleHeader", rt, new Vector2(0.5f, 1f), new Vector2(0.5f, 1f), new Vector2(0f, -148f), new Vector2(440f, 92f));
            _titleText = CreateTMP("TitleText", topPill.rectTransform, "ENDLESS RUNNER", 36, FontStyles.Bold, TextAlignmentOptions.Center,
                new Vector2(0f, 12f), new Vector2(420f, 44f));
            _subtitleText = CreateTMP("SubtitleText", topPill.rectTransform, "CITY SPRINT", 14, FontStyles.Bold, TextAlignmentOptions.Center,
                new Vector2(0f, -22f), new Vector2(360f, 22f));
            _subtitleText.characterSpacing = 5f;

            // Bottom sleek thumb cluster — tucked low so the ENTIRE hero & sneakers stay visible!
            var playBtn = CreatePillButton("PlayBtn", rt, "PLAY", new Vector2(0.5f, 0f), new Vector2(0f, 146f), new Vector2(216f, 56f), true,
                () => GameManager.Instance?.StartRun());
            playBtn.GetComponentInChildren<TextMeshProUGUI>().fontSize = 24;

            var charBtn = CreatePillButton("CharBtn", rt, "TEMPLATE", new Vector2(0.5f, 0f), new Vector2(0f, 84f), new Vector2(174f, 40f), false,
                () => GameManager.Instance?.CycleCharacter());
            _charBadgeText = charBtn.GetComponentInChildren<TextMeshProUGUI>();
            _charBadgeText.fontSize = 15;

            _promptText = CreateTMP("PromptText", rt, "SWIPE TO RUN", 13, FontStyles.Bold, TextAlignmentOptions.Center,
                Vector2.zero, new Vector2(280f, 22f));
            _promptText.rectTransform.anchorMin = _promptText.rectTransform.anchorMax = new Vector2(0.5f, 0f);
            _promptText.rectTransform.anchoredPosition = new Vector2(0f, 38f);
            _promptText.characterSpacing = 3f;
        }

        void BuildHudPanel()
        {
            _hudPanel = new GameObject("HudPanel", typeof(RectTransform));
            var rt = _hudPanel.GetComponent<RectTransform>();
            rt.SetParent(_canvasRt, false);
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one;
            rt.offsetMin = Vector2.zero; rt.offsetMax = Vector2.zero;

            // --- Top-Left Compact Telemetry Cluster (small, high-contrast pills!) ---
            var scorePill = CreatePill("ScorePill", rt, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(96f, -46f), new Vector2(156f, 52f));
            var sLbl = CreateTMP("ScoreLbl", scorePill.rectTransform, "SCORE", 10, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(2f, 13f), new Vector2(130f, 14f));
            _mutedTexts.Add(sLbl);
            _scoreText = CreateTMP("ScoreVal", scorePill.rectTransform, "0", 26, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(2f, -7f), new Vector2(132f, 30f));
            _mainTexts.Add(_scoreText);

            // Compact Coin chip right below Score
            var coinPill = CreatePill("CoinPill", rt, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(68f, -96f), new Vector2(100f, 30f));
            _coinDot = CreateCircle("CoinDot", coinPill.rectTransform, new Vector2(0f, 0.5f), new Vector2(16f, 0f), 12f, Palette.Current.HudCoin);
            _coinsText = CreateTMP("CoinsVal", coinPill.rectTransform, "0", 17, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(10f, 0f), new Vector2(62f, 24f));

            // Compact Distance chip neatly beside Coin chip
            var distPill = CreatePill("DistPill", rt, new Vector2(0f, 1f), new Vector2(0f, 1f), new Vector2(168f, -96f), new Vector2(88f, 30f));
            _distText = CreateTMP("DistVal", distPill.rectTransform, "0m", 16, FontStyles.Bold, TextAlignmentOptions.Center,
                Vector2.zero, new Vector2(78f, 24f));
            _mainTexts.Add(_distText);

            // --- Top-Right Micro Controls Cluster ---
            var pauseBtn = CreatePillButton("PauseBtn", rt, "II", new Vector2(1f, 1f), new Vector2(-42f, -46f), new Vector2(46f, 46f), true,
                () => GameManager.Instance?.TogglePause());
            pauseBtn.GetComponentInChildren<TextMeshProUGUI>().fontSize = 18;

            var swapBtn = CreatePillButton("HudCharBtn", rt, "TEMPLATE", new Vector2(1f, 1f), new Vector2(-128f, -46f), new Vector2(110f, 34f), false,
                () => GameManager.Instance?.CycleCharacter());
            _hudCharBtnText = swapBtn.GetComponentInChildren<TextMeshProUGUI>();
            _hudCharBtnText.fontSize = 12;

            // Tiny Speed pill tucked cleanly below Pause
            var spdPill = CreatePill("SpeedPill", rt, new Vector2(1f, 1f), new Vector2(1f, 1f), new Vector2(-64f, -90f), new Vector2(92f, 24f));
            _speedText = CreateTMP("SpeedVal", spdPill.rectTransform, "12.0 m/s", 12, FontStyles.Bold, TextAlignmentOptions.Center,
                Vector2.zero, new Vector2(86f, 18f));
            _mutedTexts.Add(_speedText);

            // --- Slim Power-Up Bars (only visible when active) ---
            _powerBarGroup = new GameObject("PowerBars", typeof(RectTransform));
            var prt = _powerBarGroup.GetComponent<RectTransform>();
            prt.SetParent(rt, false);
            prt.anchorMin = prt.anchorMax = new Vector2(0f, 1f);
            prt.anchoredPosition = new Vector2(102f, -158f);
            prt.sizeDelta = new Vector2(172f, 84f);

            (_magnetRow, _magnetFill) = CreatePowerRow("MagnetRow", prt, "MAGNET", 26f, Palette.Current.PowerMagnet);
            (_jetpackRow, _jetpackFill) = CreatePowerRow("JetpackRow", prt, "JETPACK", 0f, Palette.Current.PowerJetpack);
            (_multRow, _multFill) = CreatePowerRow("MultRow", prt, "2X", -26f, Palette.Current.PowerMultiplier);

            // Floating Milestone text (no background box!)
            _milestoneText = CreateTMP("MilestoneBanner", rt, "", 38, FontStyles.Bold, TextAlignmentOptions.Center,
                new Vector2(0f, 160f), new Vector2(400f, 56f));
            _milestoneRt = _milestoneText.rectTransform;
            _milestoneText.gameObject.SetActive(false);
        }

        (GameObject, Image) CreatePowerRow(string name, RectTransform parent, string label, float y, Color fillCol)
        {
            var bg = CreatePill(name, parent, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0f, y), new Vector2(168f, 20f));
            var fill = CreateSlicedImage("Fill", bg.rectTransform, Vector2.zero, Vector2.one, Vector2.zero, new Vector2(-4f, -4f), fillCol, _pillSprite);
            fill.type = Image.Type.Filled;
            fill.fillMethod = Image.FillMethod.Horizontal;
            fill.fillOrigin = 0;
            fill.fillAmount = 1f;

            var lbl = CreateTMP("Lbl", bg.rectTransform, label, 10, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(8f, 0f), new Vector2(140f, 16f));
            _mainTexts.Add(lbl);
            bg.gameObject.SetActive(false);
            return (bg.gameObject, fill);
        }

        void BuildPausePanel()
        {
            _pausePanel = CreateModal("PausePanel", "PAUSED", new Vector2(360f, 320f), out RectTransform card);
            CreatePillButton("ResumeBtn", card, "RESUME", new Vector2(0.5f, 0.5f), new Vector2(0f, 44f), new Vector2(210f, 46f), true,
                () => GameManager.Instance?.TogglePause());
            CreatePillButton("PauseRestartBtn", card, "RESTART", new Vector2(0.5f, 0.5f), new Vector2(0f, -10f), new Vector2(210f, 40f), false,
                () => GameManager.Instance?.StartRun());
            CreatePillButton("PauseSettingsBtn", card, "SETTINGS", new Vector2(0.5f, 0.5f), new Vector2(0f, -58f), new Vector2(210f, 40f), false,
                () => OpenSettings(GameState.Paused));
            CreatePillButton("PauseTitleBtn", card, "TITLE", new Vector2(0.5f, 0.5f), new Vector2(0f, -106f), new Vector2(210f, 38f), false,
                () => GameManager.Instance?.ReturnToTitle());
        }

        void BuildSettingsPanel()
        {
            _settingsPanel = CreateModal("SettingsPanel", "SETTINGS", new Vector2(380f, 320f), out RectTransform card);
            _musicSlider = CreateSliderRow("MusicRow", card, "MUSIC", 38f, PlayerPrefs.GetFloat("er_music_vol", 0.55f),
                v => GameManager.Instance?.SetMusicVolume(v));
            _sfxSlider = CreateSliderRow("SfxRow", card, "SFX", -14f, PlayerPrefs.GetFloat("er_sfx_vol", 0.85f),
                v => GameManager.Instance?.SetSfxVolume(v));
            var cbtn = CreatePillButton("SetCharBtn", card, "HERO", new Vector2(0.5f, 0.5f), new Vector2(0f, -66f), new Vector2(220f, 38f), false,
                () => GameManager.Instance?.CycleCharacter());
            _settingsCharLabel = cbtn.GetComponentInChildren<TextMeshProUGUI>();
            _settingsCharLabel.fontSize = 14;
            CreatePillButton("SetBackBtn", card, "BACK", new Vector2(0.5f, 0.5f), new Vector2(0f, -114f), new Vector2(150f, 38f), true, CloseSettings);
        }

        void BuildGameOverPanel()
        {
            _gameOverPanel = CreateModal("GameOverPanel", "RUN OVER", new Vector2(390f, 350f), out RectTransform card);
            _goNewBestBadge = CreateTMP("NewBest", card, "NEW BEST!", 15, FontStyles.Bold, TextAlignmentOptions.Center,
                new Vector2(0f, 84f), new Vector2(200f, 22f));
            _goNewBestBadge.color = Palette.Current.HudCoin;
            _goNewBestBadge.gameObject.SetActive(false);

            _goScoreText = CreateStatRow(card, "SCORE", "0", 48f);
            _goCoinsText = CreateStatRow(card, "COINS", "0", 14f);
            _goDistText = CreateStatRow(card, "DIST", "0 m", -20f);
            _goBestText = CreateStatRow(card, "BEST", "0", -54f);

            CreatePillButton("RetryBtn", card, "PLAY", new Vector2(0.5f, 0.5f), new Vector2(-84f, -112f), new Vector2(154f, 44f), true,
                () => GameManager.Instance?.StartRun());
            CreatePillButton("GoSwapBtn", card, "HERO", new Vector2(0.5f, 0.5f), new Vector2(84f, -112f), new Vector2(154f, 44f), false,
                () => GameManager.Instance?.CycleCharacter());
            CreatePillButton("GoTitleBtn", card, "TITLE", new Vector2(0.5f, 0.5f), new Vector2(0f, -158f), new Vector2(124f, 28f), false,
                () => GameManager.Instance?.ReturnToTitle()).GetComponentInChildren<TextMeshProUGUI>().fontSize = 12;
        }

        void BuildOverlays()
        {
            _flashOverlay = CreateRawImage("FlashOverlay", _canvasRt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, new Color(1f, 0.5f, 0.2f, 0f));
            _flashOverlay.raycastTarget = false;

            _fadeOverlay = CreateRawImage("FadeOverlay", _canvasRt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, new Color(0.05f, 0.08f, 0.14f, 0f));
            _fadeOverlay.raycastTarget = false;
        }

        GameObject CreateModal(string name, string header, Vector2 cardSize, out RectTransform cardRt)
        {
            var root = new GameObject(name, typeof(RectTransform));
            var rt = root.GetComponent<RectTransform>();
            rt.SetParent(_canvasRt, false);
            rt.anchorMin = Vector2.zero; rt.anchorMax = Vector2.one;
            rt.offsetMin = Vector2.zero; rt.offsetMax = Vector2.zero;

            var scrim = CreateRawImage("Scrim", rt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Palette.Current.UiScrim);
            _scrims.Add(scrim);

            var card = CreateSlicedImage("Card", rt, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, cardSize, Palette.Current.UiPanelBg, _cardSprite);
            _panelCards.Add(card);
            cardRt = card.rectTransform;

            var hdr = CreateTMP("Header", cardRt, header, 30, FontStyles.Bold, TextAlignmentOptions.Center,
                new Vector2(0f, cardSize.y * 0.5f - 42f), new Vector2(cardSize.x - 40f, 40f));
            _mainTexts.Add(hdr);
            return root;
        }

        TextMeshProUGUI CreateStatRow(RectTransform card, string label, string val, float y)
        {
            var l = CreateTMP($"Lbl_{label}", card, label, 15, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(-68f, y), new Vector2(150f, 24f));
            _mutedTexts.Add(l);
            var v = CreateTMP($"Val_{label}", card, val, 20, FontStyles.Bold, TextAlignmentOptions.Right,
                new Vector2(68f, y), new Vector2(150f, 26f));
            _mainTexts.Add(v);
            return v;
        }

        Slider CreateSliderRow(string name, RectTransform card, string label, float y, float initial, UnityEngine.Events.UnityAction<float> onChanged)
        {
            var lbl = CreateTMP($"{name}_Lbl", card, label, 12, FontStyles.Bold, TextAlignmentOptions.Left,
                new Vector2(-2f, y + 17f), new Vector2(260f, 18f));
            _mutedTexts.Add(lbl);

            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(card, false);
            rt.anchoredPosition = new Vector2(0f, y - 3f);
            rt.sizeDelta = new Vector2(260f, 18f);

            CreateSlicedImage("Bg", rt, new Vector2(0f, 0.25f), new Vector2(1f, 0.75f), Vector2.zero, Vector2.zero, Palette.Current.UiScrim, _pillSprite);
            var fillArea = CreateRect("FillArea", rt, new Vector2(0f, 0.25f), new Vector2(1f, 0.75f), Vector2.zero, Vector2.zero);
            var fill = CreateSlicedImage("Fill", fillArea, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero, Palette.Current.UiPrimary, _pillSprite);
            _primaryBtns.Add(fill);
            var handleArea = CreateRect("HandleArea", rt, Vector2.zero, Vector2.one, Vector2.zero, Vector2.zero);
            var handle = CreateCircle("Handle", handleArea, new Vector2(0f, 0.5f), Vector2.zero, 20f, Palette.Current.UiAccent);
            _accentBtns.Add(handle);

            var slider = go.AddComponent<Slider>();
            slider.fillRect = fill.rectTransform;
            slider.handleRect = handle.rectTransform;
            slider.targetGraphic = handle;
            slider.minValue = 0f;
            slider.maxValue = 1f;
            slider.value = initial;
            slider.onValueChanged.AddListener(onChanged);
            return slider;
        }

        Image CreatePill(string name, RectTransform parent, Vector2 aMin, Vector2 aMax, Vector2 pos, Vector2 size)
        {
            Color c = Palette.Current.UiPanelBg;
            c.a = 0.72f;
            var img = CreateSlicedImage(name, parent, aMin, aMax, pos, size, c, _pillSprite);
            _hudPills.Add(img);
            return img;
        }

        Button CreatePillButton(string name, RectTransform parent, string label, Vector2 anchor, Vector2 pos, Vector2 size, bool primary, UnityEngine.Events.UnityAction onClick)
        {
            var img = CreateSlicedImage(name, parent, anchor, anchor, pos, size,
                primary ? Palette.Current.UiPrimary : Palette.Current.UiAccent, _pillSprite);
            if (primary) _primaryBtns.Add(img);
            else _accentBtns.Add(img);

            var btn = img.gameObject.AddComponent<Button>();
            btn.targetGraphic = img;
            var colors = btn.colors;
            colors.highlightedColor = new Color(1.10f, 1.10f, 1.10f, 1f);
            colors.pressedColor = new Color(0.84f, 0.84f, 0.84f, 1f);
            btn.colors = colors;
            btn.onClick.AddListener(onClick);

            var txt = CreateTMP("Text", img.rectTransform, label, 16, FontStyles.Bold, TextAlignmentOptions.Center,
                Vector2.zero, size - new Vector2(10f, 4f));
            _mainTexts.Add(txt);
            return btn;
        }

        Image CreateCircle(string name, RectTransform parent, Vector2 anchor, Vector2 pos, float diameter, Color col)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchorMin = rt.anchorMax = anchor;
            rt.anchoredPosition = pos;
            rt.sizeDelta = new Vector2(diameter, diameter);
            var img = go.AddComponent<Image>();
            img.sprite = _circleSprite;
            img.color = col;
            img.raycastTarget = false;
            return img;
        }

        Image CreateSlicedImage(string name, RectTransform parent, Vector2 aMin, Vector2 aMax, Vector2 pos, Vector2 size, Color col, Sprite spr)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchorMin = aMin; rt.anchorMax = aMax;
            rt.anchoredPosition = pos; rt.sizeDelta = size;
            var img = go.AddComponent<Image>();
            img.sprite = spr;
            img.type = Image.Type.Sliced;
            img.color = col;
            return img;
        }

        Image CreateRawImage(string name, RectTransform parent, Vector2 aMin, Vector2 aMax, Vector2 pos, Vector2 size, Color col)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchorMin = aMin; rt.anchorMax = aMax;
            rt.anchoredPosition = pos; rt.sizeDelta = size;
            var img = go.AddComponent<Image>();
            img.sprite = null;
            img.color = col;
            return img;
        }

        RectTransform CreateRect(string name, RectTransform parent, Vector2 aMin, Vector2 aMax, Vector2 pos, Vector2 size)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchorMin = aMin; rt.anchorMax = aMax;
            rt.anchoredPosition = pos; rt.sizeDelta = size;
            return rt;
        }

        TextMeshProUGUI CreateTMP(string name, RectTransform parent, string text, float size, FontStyles style, TextAlignmentOptions align, Vector2 pos, Vector2 box)
        {
            var go = new GameObject(name, typeof(RectTransform));
            var rt = go.GetComponent<RectTransform>();
            rt.SetParent(parent, false);
            rt.anchoredPosition = pos;
            rt.sizeDelta = box;
            var tmp = go.AddComponent<TextMeshProUGUI>();
            tmp.text = text;
            tmp.fontSize = size;
            tmp.fontStyle = style;
            tmp.alignment = align;
            tmp.color = Palette.Current.UiText;
            tmp.raycastTarget = false;
            return tmp;
        }

        static Sprite CreateRoundedSprite(int size, int radius)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            tex.wrapMode = TextureWrapMode.Clamp;
            tex.filterMode = FilterMode.Bilinear;
            float r = Mathf.Clamp(radius, 2f, size * 0.48f);
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float px = x + 0.5f;
                    float py = y + 0.5f;
                    float cx = Mathf.Clamp(px, r, size - r);
                    float cy = Mathf.Clamp(py, r, size - r);
                    float d = Mathf.Sqrt((px - cx) * (px - cx) + (py - cy) * (py - cy));
                    float a = Mathf.Clamp01(r - d + 0.75f);
                    tex.SetPixel(x, y, new Color(1f, 1f, 1f, a));
                }
            }
            tex.Apply();
            int b = Mathf.Clamp(Mathf.CeilToInt(r), 2, size / 2 - 1);
            return Sprite.Create(tex, new Rect(0f, 0f, size, size), new Vector2(0.5f, 0.5f), 100f, 0,
                SpriteMeshType.FullRect, new Vector4(b, b, b, b));
        }

        void OpenSettings(GameState returnState)
        {
            _returnFromSettings = returnState;
            _titlePanel.SetActive(false);
            _pausePanel.SetActive(false);
            _settingsPanel.SetActive(true);
            GameManager.Instance?.audioManager?.PlayUiClick();
        }

        void CloseSettings()
        {
            _settingsPanel.SetActive(false);
            if (_returnFromSettings == GameState.Paused) _pausePanel.SetActive(true);
            else _titlePanel.SetActive(true);
            GameManager.Instance?.audioManager?.PlayUiClick();
        }

        void ShowMilestone(int meters)
        {
            if (_milestoneRoutine != null) StopCoroutine(_milestoneRoutine);
            _milestoneRoutine = StartCoroutine(MilestoneRoutine(meters));
        }

        IEnumerator MilestoneRoutine(int meters)
        {
            TriggerFlash(Palette.Current.UiAccent, 0.28f, 0.14f);
            _milestoneText.text = $"{meters} m!";
            _milestoneText.color = Palette.Current.HudCoin;
            _milestoneText.gameObject.SetActive(true);
            yield return Ease.Tween(0.28f, t => _milestoneRt.localScale = Vector3.one * t, Ease.OutBack);
            yield return new WaitForSecondsRealtime(0.95f);
            yield return Ease.Tween(0.20f, t => _milestoneRt.localScale = Vector3.one * (1f - t), Ease.OutCubic);
            _milestoneText.gameObject.SetActive(false);
        }

        void SpawnFloatingText(string text, Vector3 worldPos, Color col)
        {
            Camera cam = Camera.main;
            if (cam == null || _floatingLayer == null) return;
            Vector3 sp = cam.WorldToScreenPoint(worldPos + Vector3.up * 0.6f);
            if (sp.z < 0f) return;

            RectTransformUtility.ScreenPointToLocalPointInRectangle(_floatingLayer, sp, rootCanvas.worldCamera, out Vector2 lp);
            var tmp = CreateTMP("FloatPop", _floatingLayer, text, 20, FontStyles.Bold, TextAlignmentOptions.Center, lp, new Vector2(140f, 30f));
            tmp.color = col;
            StartCoroutine(FloatRoutine(tmp, lp));
        }

        IEnumerator FloatRoutine(TextMeshProUGUI tmp, Vector2 startPos)
        {
            Color baseCol = tmp.color;
            yield return Ease.Tween(0.55f, t =>
            {
                if (tmp == null) return;
                tmp.rectTransform.anchoredPosition = startPos + new Vector2(0f, t * 64f);
                Color c = baseCol;
                c.a = 1f - t * t;
                tmp.color = c;
            }, Ease.OutCubic);
            if (tmp != null) Destroy(tmp.gameObject);
        }

        void TriggerFlash(Color col, float startAlpha, float dur)
        {
            if (_flashRoutine != null) StopCoroutine(_flashRoutine);
            _flashRoutine = StartCoroutine(FlashRoutine(col, startAlpha, dur));
        }

        IEnumerator FlashRoutine(Color col, float startAlpha, float dur)
        {
            yield return Ease.Tween(dur, t =>
            {
                Color c = col;
                c.a = Mathf.Lerp(startAlpha, 0f, t);
                _flashOverlay.color = c;
            }, Ease.OutCubic);
        }

        void TriggerFadeIn(float dur)
        {
            if (_fadeRoutine != null) StopCoroutine(_fadeRoutine);
            _fadeRoutine = StartCoroutine(FadeRoutine(dur));
        }

        IEnumerator FadeRoutine(float dur)
        {
            Color bg = Palette.Current.UiPanelBg;
            yield return Ease.Tween(dur, t =>
            {
                Color c = bg;
                c.a = Mathf.Lerp(0.50f, 0f, t);
                _fadeOverlay.color = c;
            }, Ease.OutCubic);
        }
    }
}
