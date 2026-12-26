using UnityEngine;

namespace EndlessRunner
{
    /// <summary>
    /// Procedural PCM audio synthesizer with 5 ms fade envelopes and static Music/SFX gain layer.
    /// Zero external audio files required — works identically in Editor and Player builds.
    /// </summary>
    public class AudioManager : MonoBehaviour
    {
        public float MusicVolume
        {
            get => _musicVol;
            set
            {
                _musicVol = Mathf.Clamp01(value);
                if (_musicSrc != null) _musicSrc.volume = _musicVol * 0.28f;
            }
        }

        public float SfxVolume
        {
            get => _sfxVol;
            set => _sfxVol = Mathf.Clamp01(value);
        }

        float _musicVol = 0.55f;
        float _sfxVol = 0.85f;

        AudioSource _musicSrc;
        AudioSource _sfxSrc;

        AudioClip _coinClip;
        AudioClip _powerClip;
        AudioClip _jumpClip;
        AudioClip _doubleJumpClip;
        AudioClip _slideClip;
        AudioClip _laneClip;
        AudioClip _padClip;
        AudioClip _hitClip;
        AudioClip _milestoneClip;
        AudioClip _clickClip;
        AudioClip _musicClip;

        const int SampleRate = 22050;

        void Awake()
        {
            _musicSrc = gameObject.AddComponent<AudioSource>();
            _musicSrc.loop = true;
            _musicSrc.playOnAwake = false;
            _musicSrc.spatialBlend = 0f;

            _sfxSrc = gameObject.AddComponent<AudioSource>();
            _sfxSrc.playOnAwake = false;
            _sfxSrc.spatialBlend = 0f;

            _coinClip = SynthSweep("SFX_Coin", 0.095f, 880f, 1360f, 0.36f);
            _powerClip = SynthTriad("SFX_PowerUp", new[] { 523.25f, 659.25f, 783.99f }, 0.11f, 0.34f);
            _jumpClip = SynthSweep("SFX_Jump", 0.13f, 220f, 520f, 0.26f);
            _doubleJumpClip = SynthSweep("SFX_DoubleJump", 0.16f, 340f, 780f, 0.28f);
            _slideClip = SynthNoise("SFX_Slide", 0.18f, 0.16f, true);
            _laneClip = SynthSweep("SFX_Lane", 0.055f, 310f, 440f, 0.16f);
            _padClip = SynthSweep("SFX_Pad", 0.24f, 190f, 920f, 0.34f);
            _hitClip = SynthHit("SFX_Hit", 0.30f);
            _milestoneClip = SynthTriad("SFX_Milestone", new[] { 587.33f, 739.99f, 880f, 1174.66f }, 0.10f, 0.32f);
            _clickClip = SynthNoise("SFX_Click", 0.024f, 0.20f, false);
            _musicClip = SynthAmbientPulse("MUS_RunnerBed", 4.0f);

            _musicSrc.clip = _musicClip;
            _musicSrc.volume = _musicVol * 0.28f;
            _musicSrc.Play();
        }

        void PlayOneShot(AudioClip clip, float gain = 1f, float pitchJitter = 0f)
        {
            if (clip == null || _sfxVol <= 0.001f) return;
            _sfxSrc.pitch = pitchJitter > 0f ? Random.Range(1f - pitchJitter, 1f + pitchJitter) : 1f;
            _sfxSrc.PlayOneShot(clip, _sfxVol * gain);
        }

        public void PlayPickupCoin() => PlayOneShot(_coinClip, 0.65f, 0.08f);
        public void PlayPowerUp() => PlayOneShot(_powerClip, 0.85f);
        public void PlayJump() => PlayOneShot(_jumpClip, 0.62f, 0.05f);
        public void PlayDoubleJump() => PlayOneShot(_doubleJumpClip, 0.72f, 0.04f);
        public void PlaySlide() => PlayOneShot(_slideClip, 0.55f, 0.06f);
        public void PlayLaneSwap() => PlayOneShot(_laneClip, 0.45f, 0.06f);
        public void PlayJumpPad() => PlayOneShot(_padClip, 0.80f);
        public void PlayHit() => PlayOneShot(_hitClip, 0.95f);
        public void PlayMilestone() => PlayOneShot(_milestoneClip, 0.85f);
        public void PlayUiClick() => PlayOneShot(_clickClip, 0.65f, 0.03f);

        static void ApplyEdgeFade(float[] data, float fadeSec = 0.005f)
        {
            int fade = Mathf.Min(data.Length / 2, Mathf.RoundToInt(fadeSec * SampleRate));
            for (int i = 0; i < fade; i++)
            {
                float w = (float)i / fade;
                data[i] *= w;
                data[data.Length - 1 - i] *= w;
            }
        }

        static AudioClip SynthSweep(string name, float dur, float f0, float f1, float amp)
        {
            int n = Mathf.RoundToInt(dur * SampleRate);
            float[] d = new float[n];
            float phase = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / n;
                float freq = Mathf.Lerp(f0, f1, t * t);
                phase += 2f * Mathf.PI * freq / SampleRate;
                float env = 1f - t;
                d[i] = Mathf.Sin(phase) * env * amp;
            }
            ApplyEdgeFade(d);
            var c = AudioClip.Create(name, n, 1, SampleRate, false);
            c.SetData(d, 0);
            return c;
        }

        static AudioClip SynthTriad(string name, float[] freqs, float noteDur, float amp)
        {
            int step = Mathf.RoundToInt(noteDur * SampleRate);
            int total = step * freqs.Length + Mathf.RoundToInt(0.14f * SampleRate);
            float[] d = new float[total];
            for (int k = 0; k < freqs.Length; k++)
            {
                int start = k * step;
                float phase = 0f;
                int len = Mathf.RoundToInt(noteDur * 1.6f * SampleRate);
                for (int i = 0; i < len && start + i < total; i++)
                {
                    float t = (float)i / len;
                    phase += 2f * Mathf.PI * freqs[k] / SampleRate;
                    float wave = Mathf.Sin(phase) * 0.75f + Mathf.Sin(phase * 2f) * 0.25f;
                    d[start + i] += wave * (1f - t) * amp;
                }
            }
            ApplyEdgeFade(d);
            var c = AudioClip.Create(name, total, 1, SampleRate, false);
            c.SetData(d, 0);
            return c;
        }

        static AudioClip SynthNoise(string name, float dur, float amp, bool lowpass)
        {
            int n = Mathf.RoundToInt(dur * SampleRate);
            float[] d = new float[n];
            var rng = new System.Random(17);
            float prev = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / n;
                float s = (float)(rng.NextDouble() * 2.0 - 1.0);
                if (lowpass) { prev = prev * 0.85f + s * 0.15f; s = prev * 2.4f; }
                d[i] = s * (1f - t) * amp;
            }
            ApplyEdgeFade(d);
            var c = AudioClip.Create(name, n, 1, SampleRate, false);
            c.SetData(d, 0);
            return c;
        }

        static AudioClip SynthHit(string name, float dur)
        {
            int n = Mathf.RoundToInt(dur * SampleRate);
            float[] d = new float[n];
            var rng = new System.Random(99);
            float phase = 0f;
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / n;
                phase += 2f * Mathf.PI * Mathf.Lerp(145f, 42f, t) / SampleRate;
                float thump = Mathf.Sin(phase) * 0.6f;
                float crunch = (float)(rng.NextDouble() * 2.0 - 1.0) * 0.35f * (1f - t);
                d[i] = (thump + crunch) * (1f - t);
            }
            ApplyEdgeFade(d);
            var c = AudioClip.Create(name, n, 1, SampleRate, false);
            c.SetData(d, 0);
            return c;
        }

        static AudioClip SynthAmbientPulse(string name, float dur)
        {
            int n = Mathf.RoundToInt(dur * SampleRate);
            float[] d = new float[n];
            float p1 = 0f, p2 = 0f;
            for (int i = 0; i < n; i++)
            {
                float sec = (float)i / SampleRate;
                float beat = Mathf.Repeat(sec * 2.0f, 1f);
                float pulseEnv = Mathf.Exp(-beat * 5.0f) * 0.5f + 0.25f;
                float note = (sec % 4f) < 2f ? 65.41f : ((sec % 4f) < 3f ? 73.42f : 82.41f);
                p1 += 2f * Mathf.PI * note / SampleRate;
                p2 += 2f * Mathf.PI * (note * 2.0f) / SampleRate;
                d[i] = (Mathf.Sin(p1) * 0.45f + Mathf.Sin(p2) * 0.16f) * pulseEnv * 0.42f;
            }
            ApplyEdgeFade(d, 0.02f);
            var c = AudioClip.Create(name, n, 1, SampleRate, false);
            c.SetData(d, 0);
            return c;
        }
    }
}
