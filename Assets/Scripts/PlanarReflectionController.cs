using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace EndlessRunner
{
    /// <summary>
    /// Real-time planar reflection system for the wet endless-runner road surface.
    /// Uses an exact plane-reflection matrix + oblique clip plane in LateUpdate()
    /// into a half-res HDR RenderTexture feeding EndlessRunner/PlanarRoadReflection.
    /// </summary>
    public class PlanarReflectionController : MonoBehaviour
    {
        [Header("Scene References")]
        public Camera sourceCamera;
        public Renderer reflectionPlane;
        public Material reflectionMaterial;
        [Range(0.25f, 1.0f)] public float resolutionScale = 0.5f;
        public float planeY = 0.015f;
        public bool reflectionsEnabled = false;

        Camera _reflCam;
        RenderTexture _rt;
        int _rtW;
        int _rtH;
        float _scrollZ;
        float _targetStrength = 0f;

        static readonly int PropReflTex = Shader.PropertyToID("_ReflectionTex");
        static readonly int PropStrength = Shader.PropertyToID("_Strength");
        static readonly int PropScrollZ = Shader.PropertyToID("_ScrollZ");
        static readonly int PropWetness = Shader.PropertyToID("_Wetness");
        static readonly int PropTint = Shader.PropertyToID("_Tint");

        void OnEnable()
        {
            if (reflectionsEnabled)
                EnsureResources();
            else if (reflectionPlane != null)
                reflectionPlane.enabled = false;
        }

        void OnDisable()
        {
            ReleaseResources();
        }

        void OnDestroy()
        {
            ReleaseResources();
        }

        public void ApplyPalette(ThemePalette pal)
        {
            _targetStrength = reflectionsEnabled ? pal.PlanarReflectionStrength : 0f;
            if (reflectionPlane != null)
                reflectionPlane.enabled = _targetStrength > 0.001f;
            if (reflectionMaterial == null) return;
            reflectionMaterial.SetFloat(PropStrength, _targetStrength);
            reflectionMaterial.SetFloat(PropWetness, 0f);
        }

        void LateUpdate()
        {
            if (!reflectionsEnabled || _targetStrength <= 0.001f)
            {
                if (reflectionPlane != null && reflectionPlane.enabled)
                    reflectionPlane.enabled = false;
                return;
            }
            Camera cam = sourceCamera != null ? sourceCamera : Camera.main;
            if (cam == null || reflectionPlane == null || reflectionMaterial == null) return;

            if (Application.isPlaying && GameManager.Instance != null)
            {
                if (GameManager.Instance.State == GameState.Playing)
                    _scrollZ += GameManager.Instance.CurrentSpeed * Time.deltaTime;

                float py = GameManager.Instance.player != null ? GameManager.Instance.player.transform.position.y : 0f;
                float fade = py > 0.35f ? Mathf.Clamp01(1f - (py - 0.35f) / 1.8f) : 1f;
                reflectionMaterial.SetFloat(PropStrength, _targetStrength * fade);
                reflectionMaterial.SetFloat(PropScrollZ, _scrollZ);
            }

            if (cam.transform.position.y <= planeY + 0.08f) return;

            EnsureResources();
            if (_rt == null || _reflCam == null) return;

            bool prevEnabled = reflectionPlane.enabled;
            reflectionPlane.enabled = false;

            _reflCam.fieldOfView = cam.fieldOfView;
            _reflCam.aspect = cam.aspect;
            _reflCam.nearClipPlane = cam.nearClipPlane;
            _reflCam.farClipPlane = Mathf.Min(160f, cam.farClipPlane);
            _reflCam.allowHDR = true;
            _reflCam.allowMSAA = false;
            _reflCam.clearFlags = cam.clearFlags;
            _reflCam.backgroundColor = cam.backgroundColor;
            _reflCam.cullingMask = cam.cullingMask;

            // Exact plane reflection matrix across horizontal plane Y = planeY
            Vector4 plane = new Vector4(0f, 1f, 0f, -planeY);
            Matrix4x4 reflMat = CalculateReflectionMatrix(plane);
            _reflCam.worldToCameraMatrix = cam.worldToCameraMatrix * reflMat;

            // Sync transform position for skybox / LOD distance calculations
            Vector3 p = cam.transform.position;
            p.y = 2f * planeY - p.y;
            _reflCam.transform.position = p;

            // Oblique near clip plane so below-ground geometry never leaks into reflections
            Vector4 clipPlaneCS = CameraSpacePlane(_reflCam, new Vector3(0f, planeY, 0f), Vector3.up, 1.0f);
            _reflCam.projectionMatrix = cam.CalculateObliqueMatrix(clipPlaneCS);

            bool oldInvert = GL.invertCulling;
            GL.invertCulling = true;
            _reflCam.targetTexture = _rt;
            _reflCam.Render();
            GL.invertCulling = oldInvert;

            reflectionPlane.enabled = prevEnabled;
            reflectionMaterial.SetTexture(PropReflTex, _rt);
        }

        static Matrix4x4 CalculateReflectionMatrix(Vector4 plane)
        {
            Matrix4x4 m = Matrix4x4.identity;
            m.m00 = 1f - 2f * plane[0] * plane[0];
            m.m01 = -2f * plane[0] * plane[1];
            m.m02 = -2f * plane[0] * plane[2];
            m.m03 = -2f * plane[3] * plane[0];

            m.m10 = -2f * plane[1] * plane[0];
            m.m11 = 1f - 2f * plane[1] * plane[1];
            m.m12 = -2f * plane[1] * plane[2];
            m.m13 = -2f * plane[3] * plane[1];

            m.m20 = -2f * plane[2] * plane[0];
            m.m21 = -2f * plane[2] * plane[1];
            m.m22 = 1f - 2f * plane[2] * plane[2];
            m.m23 = -2f * plane[3] * plane[2];
            return m;
        }

        static Vector4 CameraSpacePlane(Camera cam, Vector3 pos, Vector3 normal, float sideSign)
        {
            Vector3 offsetPos = pos + normal * 0.02f;
            Matrix4x4 m = cam.worldToCameraMatrix;
            Vector3 cpos = m.MultiplyPoint(offsetPos);
            Vector3 cnorm = m.MultiplyVector(normal).normalized * sideSign;
            return new Vector4(cnorm.x, cnorm.y, cnorm.z, -Vector3.Dot(cpos, cnorm));
        }

        void EnsureResources()
        {
            int w = Mathf.Clamp(Mathf.RoundToInt(Screen.width * resolutionScale), 320, 1280);
            int h = Mathf.Clamp(Mathf.RoundToInt(Screen.height * resolutionScale), 180, 720);
            if (_rt == null || _rtW != w || _rtH != h)
            {
                if (_rt != null) _rt.Release();
                _rtW = w;
                _rtH = h;
                _rt = new RenderTexture(w, h, 16, RenderTextureFormat.DefaultHDR)
                {
                    name = "RT_PlanarReflection",
                    filterMode = FilterMode.Bilinear,
                    wrapMode = TextureWrapMode.Clamp,
                    useMipMap = false
                };
                _rt.Create();
            }

            if (_reflCam == null)
            {
                var go = new GameObject("_PlanarReflectionCam");
                go.hideFlags = HideFlags.HideAndDontSave;
                _reflCam = go.AddComponent<Camera>();
                _reflCam.enabled = false;
                var ucd = go.AddComponent<UniversalAdditionalCameraData>();
                ucd.renderPostProcessing = false;
                ucd.renderShadows = false;
                ucd.antialiasing = AntialiasingMode.None;
            }

            if (reflectionMaterial != null)
                reflectionMaterial.SetTexture(PropReflTex, _rt);
        }

        void ReleaseResources()
        {
            if (_rt != null)
            {
                _rt.Release();
                DestroyImmediate(_rt);
                _rt = null;
            }
            if (_reflCam != null)
            {
                DestroyImmediate(_reflCam.gameObject);
                _reflCam = null;
            }
        }
    }
}
