using UnityEngine;

namespace EndlessRunner
{
    public enum ObstacleKind
    {
        BarrierLow,     // Slide under (opening 0..1.06 m)
        BarrierHigh,    // Run under (sign 1.85..3.20 m blocks jump)
        WallFull,       // Must switch lane
        TrainShort,     // 10 m, jumpable roof at 2.83 m
        TrainLong,      // 20 m, jumpable roof at 2.83 m
        Spikes,         // Jump over
        Saw             // Jump over
    }

    /// <summary>
    /// Attached to obstacle prefabs/instances so the runner knows exact clearance and train-roof behavior.
    /// </summary>
    public class ObstacleTag : MonoBehaviour
    {
        public ObstacleKind kind;
        public bool isDeadly = true;
        public float roofHeight = 0f;
        public bool canStandOnRoof;
    }
}
