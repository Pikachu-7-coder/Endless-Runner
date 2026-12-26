using UnityEngine;
using UnityEngine.InputSystem;

namespace EndlessRunner
{
    /// <summary>
    /// Responsive 3-lane endless runner controller with input buffering, coyote time,
    /// jump + double jump + fast-fall cancel, slide hitbox shrink, jump pads, jetpack flight,
    /// and live swappable Blender-rigged character visuals.
    /// </summary>
    [RequireComponent(typeof(Rigidbody), typeof(CapsuleCollider))]
    public class RunnerController : MonoBehaviour
    {
        public GameConfig config;
        public RunnerAnimatorDriver animDriver;
        public Transform visualAnchor;

        public int CurrentLane { get; private set; } = 1; // 0=left, 1=center, 2=right
        public bool IsGrounded { get; private set; } = true;
        public bool IsSliding { get; private set; }
        public bool IsDead { get; private set; }
        public float VerticalVelocity => _velY;
        public float LateralVelocity => _laneVelX;

        Rigidbody _rb;
        CapsuleCollider _col;
        GameObject _activeVisual;

        float _velY;
        float _laneVelX;
        float _groundY;
        float _slideTimer;
        float _coyoteTimer;
        float _jumpBuffer;
        float _slideBuffer;
        int _jumpsUsed;
        bool _isJetpacking;
        float _footstepTimer;

        // Touch swipe tracking
        bool _pointerDown;
        Vector2 _pointerStart;

        const float StandHeight = 1.72f;
        const float SlideHeight = 0.86f;

        void Awake()
        {
            _rb = GetComponent<Rigidbody>();
            _rb.isKinematic = true;
            _rb.useGravity = false;

            _col = GetComponent<CapsuleCollider>();
            _col.radius = 0.34f;
            SetColliderStanding();

            if (animDriver == null)
                animDriver = gameObject.AddComponent<RunnerAnimatorDriver>();
            if (visualAnchor == null)
            {
                var go = new GameObject("VisualAnchor");
                go.transform.SetParent(transform, false);
                visualAnchor = go.transform;
            }
        }

        public void SetCharacter(CharacterDef def)
        {
            if (def == null || def.characterPrefab == null) return;
            RunnerAnimState prevState = animDriver != null ? animDriver.CurrentState : RunnerAnimState.Idle;
            if (_activeVisual != null)
                Destroy(_activeVisual);

            _activeVisual = Instantiate(def.characterPrefab, visualAnchor, false);
            _activeVisual.name = $"Visual_{def.characterId}";
            _activeVisual.transform.localPosition = Vector3.zero;
            // Blender FBX exports +Y forward as -Z; rotate 180 deg so runner faces +Z (down the track!).
            _activeVisual.transform.localRotation = Quaternion.Euler(0f, 180f, 0f);
            _activeVisual.transform.localScale = Vector3.one;

            Animator anim = _activeVisual.GetComponentInChildren<Animator>();
            if (def.atlasMaterial != null)
            {
                foreach (Renderer r in _activeVisual.GetComponentsInChildren<Renderer>())
                    r.sharedMaterial = def.atlasMaterial;
            }

            // Pass visualAnchor so TickProcedural pitches/banks cleanly without overwriting the 180° model offset!
            animDriver.Bind(anim, visualAnchor);
            if (GameManager.Instance != null && GameManager.Instance.State == GameState.Playing && !IsDead)
            {
                RunnerAnimState resume = prevState == RunnerAnimState.Idle ? RunnerAnimState.Run : prevState;
                animDriver.RequestState(resume, 0.0f);
            }
        }

        public void ResetToTitle()
        {
            CurrentLane = 1;
            _velY = 0f;
            _laneVelX = 0f;
            _groundY = 0f;
            _slideTimer = 0f;
            _jumpsUsed = 0;
            _isJetpacking = false;
            IsGrounded = true;
            IsSliding = false;
            IsDead = false;
            _jumpBuffer = 0f;
            _slideBuffer = 0f;
            transform.position = Vector3.zero;
            SetColliderStanding();
            animDriver.RequestState(RunnerAnimState.Idle, 0.05f);
        }

        public void ResetForRun()
        {
            CurrentLane = 1;
            _velY = 0f;
            _laneVelX = 0f;
            _groundY = 0f;
            _slideTimer = 0f;
            _jumpsUsed = 0;
            _isJetpacking = false;
            IsGrounded = true;
            IsSliding = false;
            IsDead = false;
            _jumpBuffer = 0f;
            _slideBuffer = 0f;
            _coyoteTimer = config.coyoteTime;
            transform.position = Vector3.zero;
            SetColliderStanding();
            animDriver.RequestState(RunnerAnimState.Run, 0.08f);
        }

        public void EnterJetpack()
        {
            _isJetpacking = true;
            IsSliding = false;
            _slideTimer = 0f;
            _jumpsUsed = 0;
            SetColliderStanding();
            animDriver.RequestState(RunnerAnimState.JumpAir, 0.14f);
            animDriver.TriggerSquash(1.12f, 0.90f, 0.18f);
        }

        public void PlayDeath()
        {
            IsDead = true;
            _isJetpacking = false;
            _velY = 0f;
            animDriver.RequestState(RunnerAnimState.Death, 0.08f);
        }

        public void TriggerPickupPop()
        {
            if (!IsDead)
                animDriver.TriggerSquash(1.09f, 1.09f, 0.12f);
        }

        // Programmatic inputs (also useful for automated Play Mode verification!)
        public void InputLeft()
        {
            if (IsDead) return;
            int prev = CurrentLane;
            CurrentLane = Mathf.Max(0, CurrentLane - 1);
            if (CurrentLane != prev)
            {
                GameManager.Instance?.audioManager?.PlayLaneSwap();
                GameManager.Instance?.vfxManager?.PlayFootDust(transform.position);
            }
        }

        public void InputRight()
        {
            if (IsDead) return;
            int prev = CurrentLane;
            CurrentLane = Mathf.Min(config.laneCount - 1, CurrentLane + 1);
            if (CurrentLane != prev)
            {
                GameManager.Instance?.audioManager?.PlayLaneSwap();
                GameManager.Instance?.vfxManager?.PlayFootDust(transform.position);
            }
        }

        public void InputJump()
        {
            if (IsDead) return;
            _jumpBuffer = config.inputBufferTime;
        }

        public void InputSlide()
        {
            if (IsDead) return;
            _slideBuffer = config.inputBufferTime;
        }

        void Update()
        {
            GameManager gm = GameManager.Instance;
            if (gm == null) return;

            if (gm.State == GameState.Title)
            {
                animDriver.TickProcedural(Time.deltaTime, 0f, 0f, false, false, false, false);
                return;
            }

            if (gm.State == GameState.Paused)
                return;

            ReadInput(gm);

            if (IsDead)
            {
                // Settle smoothly onto floor during death collapse
                Vector3 dp = transform.position;
                if (dp.y > _groundY)
                {
                    _velY -= config.gravity * Time.deltaTime;
                    dp.y = Mathf.Max(_groundY, dp.y + _velY * Time.deltaTime);
                    transform.position = dp;
                }
                animDriver.TickProcedural(Time.deltaTime, 0f, 0f, false, false, false, true);
                return;
            }

            float dt = Time.deltaTime;
            _jumpBuffer = Mathf.Max(0f, _jumpBuffer - dt);
            _slideBuffer = Mathf.Max(0f, _slideBuffer - dt);

            // Sync jetpack end
            if (_isJetpacking && !gm.IsJetpackActive)
            {
                _isJetpacking = false;
                _velY = -1f;
            }

            // Smooth lateral lane damping
            float targetX = config.GetLaneX(CurrentLane);
            Vector3 pos = transform.position;
            pos.x = Mathf.SmoothDamp(pos.x, targetX, ref _laneVelX, config.laneSwitchSmoothTime, 999f, dt);

            // Compute ground elevation underneath player (track ramp OR train roof!)
            _groundY = gm.worldSpawner != null ? gm.worldSpawner.SampleSupportHeight(pos.x, pos.z, pos.y) : 0f;

            if (_isJetpacking)
            {
                IsGrounded = false;
                pos.y = Mathf.Lerp(pos.y, config.jetpackHeight, Mathf.Clamp01(dt * 4.5f));
                _velY = 0f;
                gm.vfxManager?.TickJetpackTrail(transform.position);
            }
            else
            {
                // Slide buffer handling (including fast-fall slam from mid-air!)
                if (_slideBuffer > 0f && !IsSliding)
                {
                    _slideBuffer = 0f;
                    if (!IsGrounded)
                        _velY = config.fastFallVelocity;
                    StartSlide(gm);
                }

                // Jump buffer handling (ground/coyote jump OR double jump!)
                if (_jumpBuffer > 0f)
                {
                    CharacterDef ch = gm.ActiveCharacter;
                    float jMult = ch != null ? ch.jumpVelocityMultiplier : 1f;
                    if (IsGrounded || _coyoteTimer > 0f)
                    {
                        _jumpBuffer = 0f;
                        _coyoteTimer = 0f;
                        EndSlideImmediate();
                        _velY = config.jumpVelocity * jMult;
                        IsGrounded = false;
                        _jumpsUsed = 1;
                        animDriver.ForcePlay(RunnerAnimState.JumpStart, 0.06f);
                        animDriver.TriggerSquash(1.14f, 0.90f, 0.14f);
                        gm.audioManager?.PlayJump();
                        gm.vfxManager?.PlayFootDust(pos);
                    }
                    else if (_jumpsUsed < 2)
                    {
                        _jumpBuffer = 0f;
                        EndSlideImmediate();
                        _velY = config.doubleJumpVelocity * jMult;
                        _jumpsUsed = 2;
                        animDriver.ForcePlay(RunnerAnimState.DoubleJump, 0.06f);
                        animDriver.TriggerSquash(1.12f, 0.92f, 0.14f);
                        gm.audioManager?.PlayDoubleJump();
                        gm.vfxManager?.PlayDoubleJumpBurst(pos);
                    }
                }

                // Slide countdown & metallic asphalt sparks
                if (IsSliding)
                {
                    if (IsGrounded)
                        gm.vfxManager?.TickSlideSparks(pos);
                    _slideTimer -= dt;
                    if (_slideTimer <= 0f)
                    {
                        IsSliding = false;
                        SetColliderStanding();
                        if (IsGrounded)
                            animDriver.RequestState(RunnerAnimState.SlideEnd, 0.08f);
                    }
                }

                // Vertical gravity integration
                bool wasGrounded = IsGrounded;
                _velY -= config.gravity * dt;
                pos.y += _velY * dt;

                if (pos.y <= _groundY && _velY <= 0.1f)
                {
                    pos.y = _groundY;
                    _velY = 0f;
                    IsGrounded = true;
                    _coyoteTimer = config.coyoteTime;
                    _jumpsUsed = 0;

                    if (!wasGrounded)
                    {
                        animDriver.TriggerSquash(0.84f, 1.13f, 0.13f);
                        gm.vfxManager?.PlayFootDust(pos);
                        if (IsSliding)
                            animDriver.RequestState(RunnerAnimState.SlideLoop, 0.08f);
                        else
                            animDriver.ForcePlay(RunnerAnimState.JumpLand, 0.06f);
                    }
                }
                else
                {
                    IsGrounded = false;
                    _coyoteTimer = Mathf.Max(0f, _coyoteTimer - dt);
                }

                // Running footstep puffs
                if (IsGrounded && !IsSliding)
                {
                    _footstepTimer -= dt * Mathf.Lerp(1.0f, 1.6f, gm.SpeedRatio);
                    if (_footstepTimer <= 0f)
                    {
                        _footstepTimer = 0.28f;
                        gm.vfxManager?.PlayFootDust(pos);
                    }
                }
            }

            pos.z = 0f; // World moves backward -Z; keeps floating precision sharp forever!
            transform.position = pos;

            // Ensure runner enters Run smoothly when grounded & idle
            if (IsGrounded && !IsSliding && !_isJetpacking &&
                (animDriver.CurrentState == RunnerAnimState.Idle || animDriver.CurrentState == RunnerAnimState.JumpAir))
            {
                animDriver.RequestState(RunnerAnimState.Run, 0.10f);
            }

            animDriver.TickProcedural(dt, gm.SpeedRatio, _laneVelX, IsGrounded && !IsSliding, !IsGrounded, _isJetpacking, IsDead);
        }

        void StartSlide(GameManager gm)
        {
            CharacterDef ch = gm.ActiveCharacter;
            IsSliding = true;
            _slideTimer = config.slideDuration * (ch != null ? ch.slideDurationMultiplier : 1f);
            SetColliderSliding();
            animDriver.ForcePlay(RunnerAnimState.SlideStart, 0.06f);
            animDriver.TriggerSquash(0.86f, 1.10f, 0.12f);
            gm.audioManager?.PlaySlide();
            gm.vfxManager?.PlayFootDust(transform.position);
        }

        void EndSlideImmediate()
        {
            if (!IsSliding) return;
            IsSliding = false;
            _slideTimer = 0f;
            SetColliderStanding();
        }

        void SetColliderStanding()
        {
            _col.height = StandHeight;
            _col.center = new Vector3(0f, StandHeight * 0.5f, 0f);
        }

        void SetColliderSliding()
        {
            _col.height = SlideHeight;
            _col.center = new Vector3(0f, SlideHeight * 0.5f, 0f);
        }

        void ReadInput(GameManager gm)
        {
            Keyboard kb = Keyboard.current;
            if (kb != null)
            {
                if (kb.escapeKey.wasPressedThisFrame || kb.pKey.wasPressedThisFrame)
                {
                    gm.TogglePause();
                    return;
                }
                if (kb.leftArrowKey.wasPressedThisFrame || kb.aKey.wasPressedThisFrame) InputLeft();
                if (kb.rightArrowKey.wasPressedThisFrame || kb.dKey.wasPressedThisFrame) InputRight();
                if (kb.spaceKey.wasPressedThisFrame || kb.upArrowKey.wasPressedThisFrame || kb.wKey.wasPressedThisFrame) InputJump();
                if (kb.downArrowKey.wasPressedThisFrame || kb.sKey.wasPressedThisFrame) InputSlide();
                if (kb.cKey.wasPressedThisFrame || kb.tabKey.wasPressedThisFrame) gm.CycleCharacter();
            }

            // Touch / mouse drag swipe detection (80 px-ish dead zone)
            Pointer ptr = Pointer.current;
            if (ptr != null)
            {
                if (ptr.press.wasPressedThisFrame)
                {
                    _pointerDown = true;
                    _pointerStart = ptr.position.ReadValue();
                }
                else if (_pointerDown && ptr.press.isPressed)
                {
                    Vector2 delta = ptr.position.ReadValue() - _pointerStart;
                    float deadZone = Screen.dpi > 0f ? Mathf.Clamp(Screen.dpi * 0.22f, 44f, 110f) : config.swipeDeadZonePx;
                    if (delta.magnitude >= deadZone)
                    {
                        _pointerDown = false;
                        if (Mathf.Abs(delta.x) > Mathf.Abs(delta.y))
                        {
                            if (delta.x < 0f) InputLeft();
                            else InputRight();
                        }
                        else
                        {
                            if (delta.y > 0f) InputJump();
                            else InputSlide();
                        }
                    }
                }
                else if (ptr.press.wasReleasedThisFrame)
                {
                    _pointerDown = false;
                }
            }
        }

        void OnTriggerEnter(Collider other)
        {
            GameManager gm = GameManager.Instance;
            if (gm == null || gm.State != GameState.Playing || IsDead) return;

            if (other.TryGetComponent(out PickupItem pickup) && !pickup.collected)
            {
                pickup.collected = true;
                Vector3 wp = pickup.transform.position;
                pickup.gameObject.SetActive(false);
                if (pickup.kind == PickupKind.Coin)
                    gm.CollectCoin(wp);
                else
                    gm.CollectPowerUp(pickup.kind, wp);
                return;
            }

            if (other.CompareTag("Finish"))
            {
                // Reused tag for Jump Pad trigger!
                if (!_isJetpacking)
                {
                    EndSlideImmediate();
                    _velY = config.jumpPadVelocity;
                    IsGrounded = false;
                    _jumpsUsed = 1;
                    animDriver.ForcePlay(RunnerAnimState.JumpStart, 0.05f);
                    animDriver.TriggerSquash(1.18f, 0.86f, 0.16f);
                    gm.audioManager?.PlayJumpPad();
                    gm.vfxManager?.PlayPowerUpBurst(transform.position);
                }
                return;
            }

            ObstacleTag obs = other.GetComponentInParent<ObstacleTag>();
            if (obs != null && obs.isDeadly)
            {
                if (_isJetpacking) return;

                // Allow cleanly standing/landing on top of train roofs!
                if (obs.canStandOnRoof && transform.position.y >= obs.roofHeight - 0.55f && _velY <= 0.5f)
                    return;

                // Extra forgiving vertical clearance checks matching exact Blender mesh openings
                if (obs.kind == ObstacleKind.BarrierLow && IsSliding)
                    return;
                if (obs.kind == ObstacleKind.BarrierHigh && transform.position.y <= 0.25f)
                    return;

                gm.NotifyObstacleHit(obs.kind, other.ClosestPoint(transform.position + Vector3.up * 0.9f));
            }
        }
    }
}
