using Unity.Cinemachine;
using UnityEngine;

namespace EndlessRunner
{
    /// <summary>
    /// Drives the Cinemachine 3 chase camera (no hand-rolled shake transform fights!).
    /// Handles Title showcase orbit, Playing chase follow + dynamic FOV kick, and Impulse shake.
    /// </summary>
    public class CameraRigController : MonoBehaviour
    {
        public CinemachineCamera cinemachineCamera;
        public CinemachineImpulseSource impulseSource;
        public Transform target;

        [Header("Chase Tuning (Landscape Defaults)")]
        public Vector3 chaseOffset = new Vector3(0f, 3.85f, -6.3f);
        public Vector3 chaseLookOffset = new Vector3(0f, 1.35f, 10.5f);
        public float baseFov = 54f;
        public float maxFov = 68f;
        public float titleFov = 46f;

        [Header("Portrait Framing (Mobile 9:16 - 9:20)")]
        public Vector3 portraitChaseOffset = new Vector3(0f, 4.95f, -8.2f);
        public Vector3 portraitLookOffset = new Vector3(0f, 1.45f, 12.0f);
        public float portraitBaseFov = 68f;
        public float portraitMaxFov = 80f;
        public float portraitTitleFov = 60f;

        Vector3 _camVel;
        float _titleAngle;

        void Awake()
        {
            if (impulseSource == null)
                impulseSource = GetComponent<CinemachineImpulseSource>();
        }

        public void Shake(float force = 1f)
        {
            if (impulseSource != null)
                impulseSource.GenerateImpulse(force);
        }

        void LateUpdate()
        {
            GameManager gm = GameManager.Instance;
            if (cinemachineCamera == null || target == null || gm == null) return;

            Transform camTf = cinemachineCamera.transform;
            var lens = cinemachineCamera.Lens;
            bool isPortrait = Screen.height > Screen.width;

            Vector3 activeOffset = isPortrait ? portraitChaseOffset : chaseOffset;
            Vector3 activeLook = isPortrait ? portraitLookOffset : chaseLookOffset;
            float activeBaseFov = isPortrait ? portraitBaseFov : baseFov;
            float activeMaxFov = isPortrait ? portraitMaxFov : maxFov;
            float activeTitleFov = isPortrait ? portraitTitleFov : titleFov;

            if (gm.State == GameState.Title)
            {
                _titleAngle += Time.unscaledDeltaTime * 0.22f;
                float swayX = Mathf.Sin(_titleAngle) * (isPortrait ? 1.85f : 2.8f);
                Vector3 desired = isPortrait ? new Vector3(swayX, 4.35f, -8.6f) : new Vector3(swayX, 3.6f, -6.8f);
                Vector3 lookAt = new Vector3(0f, 1.35f, 4.2f);
                camTf.position = Vector3.SmoothDamp(camTf.position, desired, ref _camVel, 0.35f, 999f, Time.unscaledDeltaTime);
                camTf.rotation = Quaternion.Slerp(camTf.rotation, Quaternion.LookRotation(lookAt - camTf.position), Time.unscaledDeltaTime * 5f);
                lens.FieldOfView = Mathf.Lerp(lens.FieldOfView, activeTitleFov, Time.unscaledDeltaTime * 4f);
            }
            else
            {
                float dt = gm.State == GameState.Paused ? Time.unscaledDeltaTime : Time.deltaTime;
                Vector3 tPos = target.position;
                Vector3 desired = new Vector3(tPos.x * 0.38f, tPos.y + activeOffset.y, tPos.z + activeOffset.z);
                if (gm.IsJetpackActive) desired.y += 1.25f;

                Vector3 lookAt = new Vector3(tPos.x * 0.52f, tPos.y + activeLook.y, tPos.z + activeLook.z);
                camTf.position = Vector3.SmoothDamp(camTf.position, desired, ref _camVel, 0.14f, 999f, Mathf.Max(0.001f, dt));
                camTf.rotation = Quaternion.Slerp(camTf.rotation, Quaternion.LookRotation(lookAt - camTf.position), Mathf.Clamp01(dt * 10f));

                float targetFov = Mathf.Lerp(activeBaseFov, activeMaxFov, gm.SpeedRatio);
                if (gm.IsJetpackActive) targetFov += 4f;
                lens.FieldOfView = Mathf.Lerp(lens.FieldOfView, targetFov, Mathf.Clamp01(dt * 4f));
            }

            cinemachineCamera.Lens = lens;
        }
    }
}
