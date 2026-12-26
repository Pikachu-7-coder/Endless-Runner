Shader "EndlessRunner/PlanarRoadReflection"
{
    Properties
    {
        _ReflectionTex ("Planar Reflection", 2D) = "black" {}
        _Strength ("Reflection Strength", Range(0, 1)) = 0.48
        _FresnelPower ("Fresnel Power", Range(0.5, 6.0)) = 2.4
        _PuddleScale ("Puddle Noise Scale", Float) = 0.15
        _ScrollZ ("World Scroll Z", Float) = 0.0
        _Wetness ("Wetness Coverage", Range(0, 1)) = 0.62
        _Tint ("Reflection Tint", Color) = (1, 1, 1, 1)
        _EdgeFade ("Curb Edge Fade", Range(0.01, 0.45)) = 0.14
        _DistFadeStart ("Distance Fade Start", Float) = 36.0
        _DistFadeEnd ("Distance Fade End", Float) = 92.0
    }

    SubShader
    {
        Tags
        {
            "RenderType" = "Transparent"
            "Queue" = "Transparent-100"
            "RenderPipeline" = "UniversalPipeline"
            "IgnoreProjector" = "True"
        }

        Pass
        {
            Name "PlanarReflectionOverlay"
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            ZTest LEqual
            Cull Back

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_fog

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float2 uv : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float4 screenPos : TEXCOORD0;
                float3 positionWS : TEXCOORD1;
                float2 uv : TEXCOORD2;
                float fogCoord : TEXCOORD3;
            };

            TEXTURE2D(_ReflectionTex);
            SAMPLER(sampler_ReflectionTex);

            CBUFFER_START(UnityPerMaterial)
                float _Strength;
                float _FresnelPower;
                float _PuddleScale;
                float _ScrollZ;
                float _Wetness;
                float4 _Tint;
                float _EdgeFade;
                float _DistFadeStart;
                float _DistFadeEnd;
            CBUFFER_END

            float hash21(float2 p)
            {
                p = frac(p * float2(123.34, 456.21));
                p += dot(p, p + 45.32);
                return frac(p.x * p.y);
            }

            float vnoise(float2 p)
            {
                float2 i = floor(p);
                float2 f = frac(p);
                f = f * f * (3.0 - 2.0 * f);
                float a = hash21(i);
                float b = hash21(i + float2(1.0, 0.0));
                float c = hash21(i + float2(0.0, 1.0));
                float d = hash21(i + float2(1.0, 1.0));
                return lerp(lerp(a, b, f.x), lerp(c, d, f.x), f.y);
            }

            float fbmPuddle(float2 p)
            {
                float v = 0.0;
                v += vnoise(p) * 0.58;
                v += vnoise(p * 2.13 + 7.4) * 0.28;
                v += vnoise(p * 4.31 - 3.1) * 0.14;
                return v;
            }

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                VertexPositionInputs vpi = GetVertexPositionInputs(IN.positionOS.xyz);
                OUT.positionCS = vpi.positionCS;
                OUT.screenPos = ComputeScreenPos(vpi.positionCS);
                OUT.positionWS = vpi.positionWS;
                OUT.uv = IN.uv;
                OUT.fogCoord = ComputeFogFactor(vpi.positionCS.z);
                return OUT;
            }

            half4 frag(Varyings IN) : SV_Target
            {
                float2 screenUV = IN.screenPos.xy / max(1e-5, IN.screenPos.w);

                // Subtle wet-ripple distortion locked to scrolling road world coordinates
                float2 wuv = float2(IN.positionWS.x * _PuddleScale, (IN.positionWS.z + _ScrollZ) * _PuddleScale * 0.42);
                float puddle = fbmPuddle(wuv);
                float rippleX = (vnoise(wuv * 4.5 + float2(0.0, _Time.y * 0.35)) - 0.5) * 0.0038;
                float rippleY = (vnoise(wuv * 5.0 - float2(_Time.y * 0.25, 0.0)) - 0.5) * 0.0020;

                float2 reflUV = float2(screenUV.x + rippleX, screenUV.y + rippleY);
                reflUV = clamp(reflUV, float2(0.002, 0.002), float2(0.998, 0.998));

                half3 reflCol = SAMPLE_TEXTURE2D(_ReflectionTex, sampler_ReflectionTex, reflUV).rgb * _Tint.rgb;

                // Physically-inspired Schlick Fresnel (grazing angle reflects much stronger)
                float3 V = normalize(GetCameraPositionWS() - IN.positionWS);
                float ndotv = saturate(V.y);
                float fresnel = lerp(0.24, 1.0, pow(1.0 - ndotv, _FresnelPower));

                // Smooth rain-sheet sheen (velvety continuous gloss variation, zero harsh blotches)
                float wetMask = smoothstep(0.12, 0.92, puddle + (_Wetness - 0.5) * 0.42);
                wetMask = lerp(0.55, 1.0, wetMask);

                // Curb edge fade (UV.x across [-2.94, +2.94]) & distance horizon fade
                float edgeX = smoothstep(0.0, _EdgeFade, IN.uv.x) * smoothstep(1.0, 1.0 - _EdgeFade, IN.uv.x);
                float distFade = 1.0 - smoothstep(_DistFadeStart, _DistFadeEnd, IN.positionWS.z);

                float alpha = saturate(_Strength * fresnel * wetMask * edgeX * distFade);
                half3 finalCol = MixFog(reflCol, IN.fogCoord);
                return half4(finalCol, alpha);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
