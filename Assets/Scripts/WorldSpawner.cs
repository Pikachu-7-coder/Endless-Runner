using System.Collections.Generic;
using UnityEngine;

namespace EndlessRunner
{
    public class TrackChunk
    {
        public GameObject Root;
        public TrackKind Kind;
        public float StartZ;
        public float EntryY;
        public float ExitY;
        public readonly List<PickupItem> Pickups = new List<PickupItem>();
        public readonly List<ObstacleTag> Obstacles = new List<ObstacleTag>();
        public readonly List<Renderer> Renderers = new List<Renderer>();
    }

    public enum TrackKind
    {
        Straight,
        RampUp,
        RampDown,
        JumpPad
    }

    /// <summary>
    /// Infinite pooled world generator moving modular 20m chunks along -Z while the runner stays at Z=0.
    /// Guarantees at least one open playable lane at every obstacle row, spawns coin runs & arcs,
    /// power-ups, and rich flanking city props.
    /// </summary>
    public class WorldSpawner : MonoBehaviour
    {
        [Header("Config & Prefabs")]
        public GameConfig config;
        public GameObject trackStraightPrefab;
        public GameObject trackRampUpPrefab;
        public GameObject trackRampDownPrefab;
        public GameObject trackJumpPadPrefab;

        public GameObject obsBarrierLowPrefab;
        public GameObject obsBarrierHighPrefab;
        public GameObject obsWallFullPrefab;
        public GameObject obsTrainShortPrefab;
        public GameObject obsTrainLongPrefab;
        public GameObject obsSpikesPrefab;
        public GameObject obsSawPrefab;

        public GameObject puCoinPrefab;
        public GameObject puMagnetPrefab;
        public GameObject puJetpackPrefab;
        public GameObject puMultiplierPrefab;

        public GameObject envStreetlightPrefab;
        public GameObject envTreePrefab;
        public GameObject envBuildingAPrefab;
        public GameObject envBuildingBPrefab;
        public GameObject envTunnelPrefab;
        public GameObject envBenchPrefab;
        public GameObject envBillboardPrefab;
        public GameObject envPlanterPrefab;

        public int activeChunkCount = 8;

        readonly List<TrackChunk> _active = new List<TrackChunk>();
        Material _currentAtlasMat;
        float _currentElevation;
        int _spawnIndex;
        int _elevatedLeft;

        public void ResetWorld(bool titleShowcase)
        {
            foreach (var c in _active)
                if (c.Root != null) Destroy(c.Root);
            _active.Clear();

            _currentElevation = 0f;
            _spawnIndex = 0;
            _elevatedLeft = 0;

            float z = -20f;
            for (int i = 0; i < activeChunkCount; i++)
            {
                TrackKind kind = TrackKind.Straight;
                bool allowObstacles = !titleShowcase ? (i >= 2) : (i >= 2 && i <= 4);

                if (i == 4 && !titleShowcase)
                    kind = TrackKind.JumpPad;
                else if (i >= 5 && !titleShowcase)
                    kind = PickNextTrackKind();

                TrackChunk ch = SpawnChunk(kind, z, allowObstacles, titleShowcase);
                _active.Add(ch);
                z += config.moduleLength;
            }
        }

        public void ApplyThemeMaterial(Material mat)
        {
            _currentAtlasMat = mat;
            foreach (var ch in _active)
            {
                foreach (var r in ch.Renderers)
                    if (r != null) r.sharedMaterial = mat;
            }
        }

        void Update()
        {
            GameManager gm = GameManager.Instance;
            if (gm == null) return;

            float speed = gm.State == GameState.Playing ? gm.CurrentSpeed : 0f;
            float dt = Time.deltaTime;

            if (gm.State == GameState.Title)
            {
                // Keep coins & power-ups spinning warmly in the live Title backdrop!
                for (int i = 0; i < _active.Count; i++)
                {
                    var pickups = _active[i].Pickups;
                    for (int p = 0; p < pickups.Count; p++)
                        pickups[p]?.TickVisual(dt, null, false, 0f);
                }
                return;
            }

            if (gm.State != GameState.Playing || gm.player == null || gm.player.IsDead)
                return;

            float dz = speed * dt;
            Transform playerTf = gm.player.transform;
            bool mag = gm.IsMagnetActive;
            float magR = config.magnetRadius;

            for (int i = _active.Count - 1; i >= 0; i--)
            {
                TrackChunk ch = _active[i];
                ch.StartZ -= dz;
                ch.Root.transform.position = new Vector3(0f, ch.EntryY, ch.StartZ);

                var pickups = ch.Pickups;
                for (int p = 0; p < pickups.Count; p++)
                    pickups[p]?.TickVisual(dt, playerTf, mag, magR);

                if (ch.StartZ + config.moduleLength < -24f)
                {
                    Destroy(ch.Root);
                    _active.RemoveAt(i);
                }
            }

            // Spawn new chunks ahead seamlessly
            while (_active.Count < activeChunkCount)
            {
                TrackChunk last = _active[_active.Count - 1];
                float nextZ = last.StartZ + config.moduleLength;
                TrackKind nextKind = PickNextTrackKind();
                _active.Add(SpawnChunk(nextKind, nextZ, true, false));
            }
        }

        public float SampleSupportHeight(float x, float z, float currentY)
        {
            float baseY = 0f;
            for (int i = 0; i < _active.Count; i++)
            {
                TrackChunk ch = _active[i];
                if (z >= ch.StartZ - 0.1f && z <= ch.StartZ + config.moduleLength + 0.1f)
                {
                    float t = Mathf.Clamp01((z - ch.StartZ) / config.moduleLength);
                    if (ch.Kind == TrackKind.RampUp)
                        baseY = 3.0f * (0.5f - 0.5f * Mathf.Cos(Mathf.PI * t));
                    else if (ch.Kind == TrackKind.RampDown)
                        baseY = 3.0f * (0.5f + 0.5f * Mathf.Cos(Mathf.PI * t));
                    else
                        baseY = ch.EntryY;

                    // Check jumpable train roofs inside this chunk!
                    for (int o = 0; o < ch.Obstacles.Count; o++)
                    {
                        ObstacleTag obs = ch.Obstacles[o];
                        if (obs == null || !obs.canStandOnRoof) continue;
                        Collider col = obs.GetComponent<Collider>();
                        if (col == null) continue;
                        Bounds b = col.bounds;
                        if (x >= b.min.x - 0.25f && x <= b.max.x + 0.25f &&
                            z >= b.min.z - 0.20f && z <= b.max.z + 0.20f &&
                            currentY >= obs.roofHeight - 0.65f)
                        {
                            baseY = Mathf.Max(baseY, obs.roofHeight);
                        }
                    }
                    break;
                }
            }
            return baseY;
        }

        TrackKind PickNextTrackKind()
        {
            if (_currentElevation > 0.5f)
            {
                if (_elevatedLeft > 0)
                {
                    _elevatedLeft--;
                    return TrackKind.Straight;
                }
                return TrackKind.RampDown;
            }

            float r = Random.value;
            if (r < 0.14f) return TrackKind.JumpPad;
            if (r < 0.28f)
            {
                _elevatedLeft = 1;
                return TrackKind.RampUp;
            }
            return TrackKind.Straight;
        }

        TrackChunk SpawnChunk(TrackKind kind, float startZ, bool allowObstacles, bool titleShowcase)
        {
            _spawnIndex++;
            float entryY = _currentElevation;
            float exitY = entryY;

            GameObject prefab = trackStraightPrefab;
            switch (kind)
            {
                case TrackKind.RampUp:
                    prefab = trackRampUpPrefab;
                    exitY = 3.0f;
                    break;
                case TrackKind.RampDown:
                    prefab = trackRampDownPrefab;
                    entryY = 0f; // track_ramp_down FBX top already sits at local Y=+3.0!
                    exitY = 0f;
                    break;
                case TrackKind.JumpPad:
                    prefab = trackJumpPadPrefab;
                    break;
            }

            var root = new GameObject($"Chunk_{_spawnIndex}_{kind}");
            root.transform.SetParent(transform, false);
            root.transform.position = new Vector3(0f, entryY, startZ);

            var chunk = new TrackChunk
            {
                Root = root,
                Kind = kind,
                StartZ = startZ,
                EntryY = entryY,
                ExitY = exitY
            };

            if (prefab != null)
            {
                GameObject trackMesh = Instantiate(prefab, root.transform, false);
                trackMesh.transform.localPosition = Vector3.zero;
                // Blender FBX track spans Z in [-20, 0]; rotate 180 deg around Y to span [0, +20] facing +Z!
                trackMesh.transform.localRotation = Quaternion.Euler(0f, 180f, 0f);
                CacheRenderers(trackMesh, chunk);
            }

            // Jump Pad trigger centered in middle lane (matches Track_Jump_Pad mesh at local Z=10)
            if (kind == TrackKind.JumpPad)
            {
                var pad = new GameObject("JumpPadTrigger");
                pad.transform.SetParent(root.transform, false);
                pad.transform.localPosition = new Vector3(0f, 0.25f, 10.0f);
                pad.tag = "Finish";
                var bc = pad.AddComponent<BoxCollider>();
                bc.isTrigger = true;
                bc.size = new Vector3(1.65f, 0.6f, 2.5f);
            }

            // Populate props on both sides of the track
            SpawnEnvironmentProps(chunk, kind == TrackKind.Straight && _spawnIndex % 9 == 0 && !titleShowcase);

            // Populate obstacles & coins on flat straights (and gentle coin trails on ramps/pads!)
            if (kind == TrackKind.RampUp || kind == TrackKind.RampDown)
            {
                int lane = Random.Range(0, config.laneCount);
                float lx = config.GetLaneX(lane);
                for (int c = 0; c < 6; c++)
                {
                    float lz = 2.5f + c * 3.0f;
                    float t = lz / config.moduleLength;
                    float ly = kind == TrackKind.RampUp
                        ? 3.0f * (0.5f - 0.5f * Mathf.Cos(Mathf.PI * t))
                        : 3.0f * (0.5f + 0.5f * Mathf.Cos(Mathf.PI * t));
                    SpawnPickup(chunk, PickupKind.Coin, new Vector3(lx, ly + 0.9f, lz), c * 0.4f);
                }
            }
            else if (kind == TrackKind.JumpPad)
            {
                // High arc of coins rewarding the jump pad launch!
                for (int c = 0; c < 7; c++)
                {
                    float t = c / 6f;
                    float lz = 10.5f + t * 8.5f;
                    float ly = 1.2f + Mathf.Sin(t * Mathf.PI) * 3.6f;
                    SpawnPickup(chunk, PickupKind.Coin, new Vector3(0f, ly, lz), c * 0.35f);
                }
            }
            else if (allowObstacles)
            {
                if (titleShowcase)
                    SpawnTitleShowcase(chunk, _spawnIndex);
                else
                    SpawnObstaclesAndPickups(chunk);
            }

            _currentElevation = exitY;
            if (_currentAtlasMat != null)
            {
                foreach (var r in chunk.Renderers)
                    if (r != null) r.sharedMaterial = _currentAtlasMat;
            }
            return chunk;
        }

        void SpawnTitleShowcase(TrackChunk chunk, int idx)
        {
            if (idx == 3)
            {
                SpawnObstacle(chunk, ObstacleKind.TrainShort, 0, 12f);
                SpawnObstacle(chunk, ObstacleKind.BarrierLow, 1, 9f);
                for (int c = 0; c < 5; c++)
                    SpawnPickup(chunk, PickupKind.Coin, new Vector3(0f, 0.95f, 2f + c * 1.4f), c * 0.4f);
                SpawnPickup(chunk, PickupKind.Jetpack, new Vector3(2f, 1.05f, 10f), 0f);
            }
            else if (idx == 4)
            {
                SpawnObstacle(chunk, ObstacleKind.WallFull, 2, 10f);
                SpawnObstacle(chunk, ObstacleKind.Spikes, 1, 12f);
            }
        }

        void SpawnObstaclesAndPickups(TrackChunk chunk)
        {
            float dist = GameManager.Instance != null ? GameManager.Instance.Distance : 0f;
            float difficulty = Mathf.Clamp01(dist / 800f);

            // Pick a guaranteed safe lane!
            int safeLane = Random.Range(0, config.laneCount);
            int blockedCount = (Random.value < Mathf.Lerp(0.30f, 0.72f, difficulty)) ? 2 : 1;

            List<int> candidates = new List<int> { 0, 1, 2 };
            candidates.Remove(safeLane);

            // Optional train in one blocked lane
            bool spawnTrain = Random.value < Mathf.Lerp(0.20f, 0.40f, difficulty);
            for (int b = 0; b < blockedCount && candidates.Count > 0; b++)
            {
                int lane = candidates[Random.Range(0, candidates.Count)];
                candidates.Remove(lane);

                if (spawnTrain && b == 0)
                {
                    bool isLong = Random.value < 0.35f;
                    ObstacleKind tk = isLong ? ObstacleKind.TrainLong : ObstacleKind.TrainShort;
                    SpawnObstacle(chunk, tk, lane, 10f);
                    // Tempting coin line along train roof!
                    int roofCoins = isLong ? 7 : 4;
                    float startZ = isLong ? 3.5f : 6.5f;
                    for (int c = 0; c < roofCoins; c++)
                        SpawnPickup(chunk, PickupKind.Coin, new Vector3(config.GetLaneX(lane), 3.65f, startZ + c * 2.0f), c * 0.3f);
                }
                else
                {
                    ObstacleKind ok = PickGroundObstacle();
                    SpawnObstacle(chunk, ok, lane, 10f);

                    // Coin arc over jumpable hazards (spikes/saw)
                    if (ok == ObstacleKind.Spikes || ok == ObstacleKind.Saw)
                    {
                        for (int c = 0; c < 5; c++)
                        {
                            float t = c / 4f;
                            float lz = 6.5f + t * 7.0f;
                            float ly = 0.9f + Mathf.Sin(t * Mathf.PI) * 1.9f;
                            SpawnPickup(chunk, PickupKind.Coin, new Vector3(config.GetLaneX(lane), ly, lz), c * 0.3f);
                        }
                    }
                }
            }

            // Spawn coin trail or rare power-up down the guaranteed safe lane
            float sx = config.GetLaneX(safeLane);
            if (Random.value < 0.22f)
            {
                float pr = Random.value;
                PickupKind pk = pr < 0.38f ? PickupKind.Magnet : (pr < 0.72f ? PickupKind.Jetpack : PickupKind.ScoreMultiplier);
                SpawnPickup(chunk, pk, new Vector3(sx, 1.05f, 10f), 0f);
            }
            else if (Random.value < 0.85f)
            {
                int nCoins = Random.Range(4, 7);
                for (int c = 0; c < nCoins; c++)
                    SpawnPickup(chunk, PickupKind.Coin, new Vector3(sx, 0.92f, 3.0f + c * 2.3f), c * 0.35f);
            }
        }

        ObstacleKind PickGroundObstacle()
        {
            float r = Random.value;
            if (r < 0.24f) return ObstacleKind.BarrierLow;
            if (r < 0.44f) return ObstacleKind.BarrierHigh;
            if (r < 0.64f) return ObstacleKind.WallFull;
            if (r < 0.82f) return ObstacleKind.Spikes;
            return ObstacleKind.Saw;
        }

        void SpawnObstacle(TrackChunk chunk, ObstacleKind kind, int lane, float localZ)
        {
            GameObject prefab = kind switch
            {
                ObstacleKind.BarrierLow => obsBarrierLowPrefab,
                ObstacleKind.BarrierHigh => obsBarrierHighPrefab,
                ObstacleKind.WallFull => obsWallFullPrefab,
                ObstacleKind.TrainShort => obsTrainShortPrefab,
                ObstacleKind.TrainLong => obsTrainLongPrefab,
                ObstacleKind.Spikes => obsSpikesPrefab,
                ObstacleKind.Saw => obsSawPrefab,
                _ => obsBarrierLowPrefab
            };
            if (prefab == null) return;

            GameObject go = Instantiate(prefab, chunk.Root.transform, false);
            go.transform.localPosition = new Vector3(config.GetLaneX(lane), 0f, localZ);
            // Face oncoming traffic/front toward player (-Z in Unity!)
            go.transform.localRotation = Quaternion.identity;

            var tag = go.AddComponent<ObstacleTag>();
            tag.kind = kind;
            tag.isDeadly = true;

            // Clean gameplay-tuned trigger colliders matching exact Blender mesh clearances!
            var col = go.AddComponent<BoxCollider>();
            col.isTrigger = true;
            switch (kind)
            {
                case ObstacleKind.BarrierLow:
                    col.center = new Vector3(0f, 1.46f, 0f);
                    col.size = new Vector3(1.75f, 0.78f, 0.32f);
                    break;
                case ObstacleKind.BarrierHigh:
                    col.center = new Vector3(0f, 2.50f, 0f);
                    col.size = new Vector3(1.76f, 1.24f, 0.28f);
                    break;
                case ObstacleKind.WallFull:
                    col.center = new Vector3(0f, 1.45f, 0f);
                    col.size = new Vector3(1.80f, 2.85f, 1.15f);
                    break;
                case ObstacleKind.TrainShort:
                    col.center = new Vector3(0f, 1.42f, 0f);
                    col.size = new Vector3(1.84f, 2.80f, 9.85f);
                    tag.canStandOnRoof = true;
                    tag.roofHeight = 2.86f;
                    break;
                case ObstacleKind.TrainLong:
                    col.center = new Vector3(0f, 1.42f, 0f);
                    col.size = new Vector3(1.84f, 2.80f, 19.70f);
                    tag.canStandOnRoof = true;
                    tag.roofHeight = 2.86f;
                    break;
                case ObstacleKind.Spikes:
                    col.center = new Vector3(0f, 0.36f, 0f);
                    col.size = new Vector3(1.74f, 0.70f, 1.12f);
                    break;
                case ObstacleKind.Saw:
                    col.center = new Vector3(0f, 0.56f, 0f);
                    col.size = new Vector3(1.50f, 1.04f, 0.36f);
                    break;
            }

            chunk.Obstacles.Add(tag);
            CacheRenderers(go, chunk);
        }

        void SpawnPickup(TrackChunk chunk, PickupKind kind, Vector3 localPos, float phase)
        {
            GameObject prefab = kind switch
            {
                PickupKind.Coin => puCoinPrefab,
                PickupKind.Magnet => puMagnetPrefab,
                PickupKind.Jetpack => puJetpackPrefab,
                PickupKind.ScoreMultiplier => puMultiplierPrefab,
                _ => puCoinPrefab
            };
            if (prefab == null) return;

            GameObject go = Instantiate(prefab, chunk.Root.transform, false);
            go.transform.localPosition = localPos;
            var col = go.AddComponent<SphereCollider>();
            col.isTrigger = true;
            col.radius = kind == PickupKind.Coin ? 0.52f : 0.68f;

            var item = go.AddComponent<PickupItem>();
            item.Init(kind, localPos.y, phase);
            chunk.Pickups.Add(item);
            CacheRenderers(go, chunk);
        }

        void SpawnEnvironmentProps(TrackChunk chunk, bool includeTunnel)
        {
            if (includeTunnel && envTunnelPrefab != null)
            {
                GameObject tun = Instantiate(envTunnelPrefab, chunk.Root.transform, false);
                tun.transform.localPosition = new Vector3(0f, 0f, 10.0f);
                CacheRenderers(tun, chunk);
            }

            for (int side = -1; side <= 1; side += 2)
            {
                float sx = side;
                if (envStreetlightPrefab != null)
                {
                    GameObject lamp = Instantiate(envStreetlightPrefab, chunk.Root.transform, false);
                    lamp.transform.localPosition = new Vector3(sx * 4.85f, 0f, 6.0f);
                    lamp.transform.localRotation = Quaternion.Euler(0f, sx < 0f ? 0f : 180f, 0f);
                    CacheRenderers(lamp, chunk);
                }

                if (envTreePrefab != null && (_spawnIndex + (side > 0 ? 1 : 0)) % 2 == 0)
                {
                    GameObject tree = Instantiate(envTreePrefab, chunk.Root.transform, false);
                    tree.transform.localPosition = new Vector3(sx * 6.9f, 0f, 14.5f);
                    tree.transform.localRotation = Quaternion.Euler(0f, Random.Range(0f, 360f), 0f);
                    CacheRenderers(tree, chunk);
                }
                else if (envPlanterPrefab != null)
                {
                    GameObject pl = Instantiate(envPlanterPrefab, chunk.Root.transform, false);
                    pl.transform.localPosition = new Vector3(sx * 5.6f, 0f, 14.5f);
                    pl.transform.localRotation = Quaternion.Euler(0f, 90f, 0f);
                    CacheRenderers(pl, chunk);
                }

                if (envBenchPrefab != null && _spawnIndex % 3 == 0)
                {
                    GameObject bn = Instantiate(envBenchPrefab, chunk.Root.transform, false);
                    bn.transform.localPosition = new Vector3(sx * 5.2f, 0f, 2.5f);
                    bn.transform.localRotation = Quaternion.Euler(0f, sx < 0f ? 90f : -90f, 0f);
                    CacheRenderers(bn, chunk);
                }

                if (!includeTunnel)
                {
                    GameObject bldg = (_spawnIndex + (side > 0 ? 1 : 0)) % 2 == 0 ? envBuildingAPrefab : envBuildingBPrefab;
                    if (bldg != null)
                    {
                        GameObject b = Instantiate(bldg, chunk.Root.transform, false);
                        b.transform.localPosition = new Vector3(sx * 13.8f, -0.5f, 10.0f);
                        b.transform.localRotation = Quaternion.Euler(0f, sx < 0f ? 90f : -90f, 0f);
                        CacheRenderers(b, chunk);
                    }
                }
            }

            if (!includeTunnel && envBillboardPrefab != null && _spawnIndex % 4 == 0)
            {
                float side = (_spawnIndex % 8 == 0) ? 1f : -1f;
                GameObject bb = Instantiate(envBillboardPrefab, chunk.Root.transform, false);
                bb.transform.localPosition = new Vector3(side * 8.2f, 0f, 10.0f);
                bb.transform.localRotation = Quaternion.Euler(0f, side * -18f, 0f);
                CacheRenderers(bb, chunk);
            }
        }

        static void CacheRenderers(GameObject go, TrackChunk chunk)
        {
            foreach (Renderer r in go.GetComponentsInChildren<Renderer>(true))
                chunk.Renderers.Add(r);
        }
    }
}
