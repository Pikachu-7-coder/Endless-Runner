using UnityEngine;

namespace EndlessRunner
{
    public enum PickupKind
    {
        Coin,
        Magnet,
        Jetpack,
        ScoreMultiplier
    }

    /// <summary>
    /// Rotates and floats pickups smoothly; handles magnet pull toward the runner.
    /// </summary>
    public class PickupItem : MonoBehaviour
    {
        public PickupKind kind = PickupKind.Coin;
        public bool collected;

        float _baseY;
        float _phase;
        bool _magnetized;

        public void Init(PickupKind pickupKind, float baseY, float phase)
        {
            kind = pickupKind;
            collected = false;
            _magnetized = false;
            _baseY = baseY;
            _phase = phase;
            transform.localScale = Vector3.one;
            gameObject.SetActive(true);
        }

        public void TickVisual(float dt, Transform playerTarget, bool magnetActive, float magnetRadius)
        {
            if (collected) return;

            float rotSpeed = kind == PickupKind.Coin ? 150f : 95f;
            transform.Rotate(0f, rotSpeed * dt, 0f, Space.World);

            if (kind == PickupKind.Coin && magnetActive && playerTarget != null)
            {
                Vector3 toPlayer = (playerTarget.position + Vector3.up * 1.0f) - transform.position;
                if (_magnetized || toPlayer.sqrMagnitude <= magnetRadius * magnetRadius)
                {
                    _magnetized = true;
                    transform.position += toPlayer.normalized * (24f * dt);
                    return;
                }
            }

            Vector3 p = transform.localPosition;
            p.y = _baseY + Mathf.Sin(Time.time * 3.4f + _phase) * (kind == PickupKind.Coin ? 0.08f : 0.14f);
            transform.localPosition = p;
        }
    }
}
