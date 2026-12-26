using UnityEngine;

namespace EndlessRunner
{
    /// <summary>
    /// Data-driven gameplay tuning matching the EndlessRunnerTemplate contract.
    /// </summary>
    [CreateAssetMenu(menuName = "EndlessRunner/Game Config", fileName = "GameConfig")]
    public class GameConfig : ScriptableObject
    {
        [Header("Track Contract")]
        public float laneWidth = 2.0f;
        public int laneCount = 3;
        public float moduleLength = 20.0f;

        [Header("Speed & Progression")]
        public float baseSpeed = 12.0f;
        public float maxSpeed = 32.0f;
        public float speedIncreasePer100m = 0.8f;

        [Header("Jump / Slide / Lane Feel")]
        public float gravity = 34.0f;
        public float jumpVelocity = 13.5f;
        public float doubleJumpVelocity = 12.5f;
        public float jumpPadVelocity = 20.0f;
        public float fastFallVelocity = -28.0f;
        public float slideDuration = 0.78f;
        public float laneSwitchSmoothTime = 0.085f;
        public float coyoteTime = 0.10f;
        public float inputBufferTime = 0.16f;

        [Header("Rules & Power-Ups")]
        public bool oneHitDeath = true;
        public float magnetRadius = 5.5f;
        public float magnetDuration = 10.0f;
        public float jetpackHeight = 4.2f;
        public float jetpackDuration = 8.0f;
        public float multiplierDuration = 20.0f;
        public float swipeDeadZonePx = 64.0f;

        public float GetLaneX(int laneIndex)
        {
            float half = (laneCount - 1) * 0.5f;
            return (laneIndex - half) * laneWidth;
        }
    }

    [System.Serializable]
    public class CharacterDef
    {
        public string characterId = "template";
        public string displayName = "Template";
        public ThemeId themeId = ThemeId.CitySprint;
        public float jumpVelocityMultiplier = 1.0f;
        public float slideDurationMultiplier = 1.0f;
        public float magnetDurationBonus = 0.0f;
        public float baseSpeedBonus = 0.0f;
        public float maxSpeedBonus = 0.0f;
        public GameObject characterPrefab;
        public Material atlasMaterial;
    }
}
