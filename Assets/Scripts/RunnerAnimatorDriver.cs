using UnityEngine;

namespace EndlessRunner
{
    public enum RunnerAnimState
    {
        Idle,
        Run,
        JumpStart,
        JumpAir,
        JumpLand,
        SlideStart,
        SlideLoop,
        SlideEnd,
        DoubleJump,
        Hit,
        Death
    }

    /// <summary>
    /// Smoothly crossfades across all 11 Blender-authored animation clips and layers
    /// procedural bank, lean, landing squash, takeoff stretch, and speed-matched stride rate.
    /// </summary>
    public class RunnerAnimatorDriver : MonoBehaviour
    {
        public Animator animator;
        public Transform visualRoot;

        public RunnerAnimState CurrentState { get; private set; } = RunnerAnimState.Idle;

        static readonly int HashIdle = Animator.StringToHash("Idle");
        static readonly int HashRun = Animator.StringToHash("Run");
        static readonly int HashJumpStart = Animator.StringToHash("Jump_Start");
        static readonly int HashJumpAir = Animator.StringToHash("Jump_Air");
        static readonly int HashJumpLand = Animator.StringToHash("Jump_Land");
        static readonly int HashSlideStart = Animator.StringToHash("Slide_Start");
        static readonly int HashSlideLoop = Animator.StringToHash("Slide_Loop");
        static readonly int HashSlideEnd = Animator.StringToHash("Slide_End");
        static readonly int HashDoubleJump = Animator.StringToHash("Double_Jump");
        static readonly int HashHit = Animator.StringToHash("Hit");
        static readonly int HashDeath = Animator.StringToHash("Death");

        Vector3 _baseScale = Vector3.one;
        float _squashTimer;
        float _squashDuration = 0.14f;
        Vector3 _squashPeak = Vector3.one;
        float _currentBank;
        float _bankVel;
        float _currentPitch;
        float _pitchVel;
        float _stateTimer;

        public void Bind(Animator newAnimator, Transform newVisualRoot)
        {
            animator = newAnimator;
            visualRoot = newVisualRoot;
            if (animator != null)
            {
                animator.applyRootMotion = false;
                animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
                animator.updateMode = AnimatorUpdateMode.Normal;
            }
            if (visualRoot != null)
                _baseScale = visualRoot.localScale;
            CurrentState = RunnerAnimState.Idle;
            _stateTimer = 0f;
            ForcePlay(RunnerAnimState.Idle, 0f);
        }

        public void RequestState(RunnerAnimState target, float crossfade = 0.10f)
        {
            if (CurrentState == target) return;
            CurrentState = target;
            _stateTimer = 0f;
            ForcePlay(target, crossfade);
        }

        public void ForcePlay(RunnerAnimState target, float crossfade = 0.08f)
        {
            if (animator == null) return;
            int hash = GetHash(target);
            if (animator.HasState(0, hash))
            {
                if (crossfade <= 0.001f)
                    animator.Play(hash, 0, 0f);
                else
                    animator.CrossFadeInFixedTime(hash, crossfade, 0, 0f);
            }
        }

        public void TriggerSquash(float yScale, float xzScale, float duration = 0.14f)
        {
            _squashPeak = new Vector3(_baseScale.x * xzScale, _baseScale.y * yScale, _baseScale.z * xzScale);
            _squashDuration = Mathf.Max(0.05f, duration);
            _squashTimer = _squashDuration;
        }

        public void TickProcedural(float dt, float speedRatio, float lateralVelocity, bool isRunning, bool isAirborne, bool isJetpack, bool isDead)
        {
            _stateTimer += dt;

            if (animator != null)
            {
                if (CurrentState == RunnerAnimState.Run)
                    animator.speed = Mathf.Clamp(0.90f + speedRatio * 0.55f, 0.90f, 1.68f);
                else if (CurrentState == RunnerAnimState.JumpAir && isJetpack)
                    animator.speed = 0.65f;
                else
                    animator.speed = 1.0f;

                // Automatic smooth handoffs after one-shot clips
                if (CurrentState == RunnerAnimState.JumpStart && _stateTimer >= 0.28f && isAirborne)
                    RequestState(RunnerAnimState.JumpAir, 0.14f);
                else if (CurrentState == RunnerAnimState.DoubleJump && _stateTimer >= 0.52f && isAirborne)
                    RequestState(RunnerAnimState.JumpAir, 0.12f);
                else if (CurrentState == RunnerAnimState.JumpLand && _stateTimer >= 0.22f && isRunning)
                    RequestState(RunnerAnimState.Run, 0.12f);
                else if (CurrentState == RunnerAnimState.SlideStart && _stateTimer >= 0.22f)
                    RequestState(RunnerAnimState.SlideLoop, 0.10f);
                else if (CurrentState == RunnerAnimState.SlideEnd && _stateTimer >= 0.22f && isRunning)
                    RequestState(RunnerAnimState.Run, 0.10f);
                else if (CurrentState == RunnerAnimState.Hit && _stateTimer >= 0.42f && isRunning && !isDead)
                    RequestState(RunnerAnimState.Run, 0.14f);
            }

            if (visualRoot == null) return;

            // Smooth banking roll into lane switches + slight forward lean while sprinting/jetpacking
            float targetBank = Mathf.Clamp(-lateralVelocity * 1.45f, -18f, 18f);
            float targetPitch = isDead ? 0f : (isJetpack ? 16f : (isRunning ? Mathf.Lerp(2f, 9f, Mathf.Clamp01(speedRatio)) : 0f));

            _currentBank = Mathf.SmoothDamp(_currentBank, targetBank, ref _bankVel, 0.08f, 999f, dt);
            _currentPitch = Mathf.SmoothDamp(_currentPitch, targetPitch, ref _pitchVel, 0.12f, 999f, dt);
            visualRoot.localRotation = Quaternion.Euler(_currentPitch, 0f, _currentBank);

            // Subtle breathing / squash-stretch spring
            if (_squashTimer > 0f)
            {
                _squashTimer -= dt;
                float u = 1f - Mathf.Clamp01(_squashTimer / _squashDuration);
                float eased = Ease.OutBack(u);
                visualRoot.localScale = Vector3.LerpUnclamped(_squashPeak, _baseScale, eased);
            }
            else if (CurrentState == RunnerAnimState.Idle)
            {
                float breath = Mathf.Sin(Time.time * 2.6f) * 0.016f;
                visualRoot.localScale = new Vector3(_baseScale.x * (1f - breath * 0.4f), _baseScale.y * (1f + breath), _baseScale.z * (1f - breath * 0.4f));
            }
            else
            {
                visualRoot.localScale = Vector3.Lerp(visualRoot.localScale, _baseScale, Mathf.Clamp01(dt * 14f));
            }
        }

        static int GetHash(RunnerAnimState s) => s switch
        {
            RunnerAnimState.Idle => HashIdle,
            RunnerAnimState.Run => HashRun,
            RunnerAnimState.JumpStart => HashJumpStart,
            RunnerAnimState.JumpAir => HashJumpAir,
            RunnerAnimState.JumpLand => HashJumpLand,
            RunnerAnimState.SlideStart => HashSlideStart,
            RunnerAnimState.SlideLoop => HashSlideLoop,
            RunnerAnimState.SlideEnd => HashSlideEnd,
            RunnerAnimState.DoubleJump => HashDoubleJump,
            RunnerAnimState.Hit => HashHit,
            RunnerAnimState.Death => HashDeath,
            _ => HashIdle
        };
    }
}
