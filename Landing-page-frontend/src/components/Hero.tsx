import { ArrowRight, ChefHat, Clock, Flame, Leaf } from 'lucide-react';
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent,
} from 'react';
import { FEATURE_PILLARS, HERO_SUSHI_IMAGE } from '../data/menu';
import { Card3D } from './Card3D';

interface HeroProps {
  landingPreview: boolean;
  onGetStarted: () => void;
  onExploreFeatures: () => void;
  onSelectSignatureDish: () => void;
}

const AMBIENT_MOTES: Array<{
  left: string;
  top: string;
  size: number;
  dur: string;
  delay: string;
  sway: string;
  opacity: number;
  warm?: boolean;
}> = [
  { left: '12%', top: '72%', size: 5, dur: '13s', delay: '-2s', sway: '18px', opacity: 0.42 },
  { left: '26%', top: '84%', size: 4, dur: '16s', delay: '-7s', sway: '-16px', opacity: 0.34, warm: true },
  { left: '42%', top: '68%', size: 6, dur: '15s', delay: '-4s', sway: '22px', opacity: 0.3 },
  { left: '53%', top: '78%', size: 3.5, dur: '12s', delay: '-9s', sway: '-14px', opacity: 0.46, warm: true },
  { left: '66%', top: '82%', size: 5.5, dur: '17s', delay: '-3s', sway: '19px', opacity: 0.38 },
  { left: '78%', top: '66%', size: 4, dur: '14s', delay: '-11s', sway: '-20px', opacity: 0.44, warm: true },
  { left: '89%', top: '76%', size: 5, dur: '15.5s', delay: '-6s', sway: '-14px', opacity: 0.32 },
  { left: '34%', top: '34%', size: 3.5, dur: '18s', delay: '-10s', sway: '15px', opacity: 0.28, warm: true },
  { left: '61%', top: '28%', size: 4.5, dur: '16.5s', delay: '-5s', sway: '-18px', opacity: 0.32 },
];

const DRIFTING_LEAVES: Array<{
  left: string;
  top: string;
  size: number;
  dur: string;
  delay: string;
  sway: string;
  opacity: number;
}> = [
  { left: '46%', top: '16%', size: 16, dur: '18s', delay: '-4s', sway: '30px', opacity: 0.24 },
  { left: '86%', top: '18%', size: 13, dur: '21s', delay: '-12s', sway: '-28px', opacity: 0.22 },
  { left: '16%', top: '20%', size: 12, dur: '22s', delay: '-8s', sway: '24px', opacity: 0.18 },
];

function CircularEmblem() {
  return (
    <div
      className="emblem-core-float relative w-[92px] h-[92px] sm:w-[112px] sm:h-[112px] md:w-[128px] md:h-[128px] lg:w-[148px] lg:h-[148px] select-none pointer-events-none"
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 180 180"
        className="w-full h-full emblem-spin text-[#cddac2]"
      >
        <defs>
          <path
            id="luna-emblem-arc"
            d="M 90,90 m -66,0 a 66,66 0 1,1 132,0 a 66,66 0 1,1 -132,0"
          />
        </defs>
        <text
          fill="currentColor"
          fontSize="9.8"
          fontWeight="500"
          letterSpacing="1.35"
          opacity="0.88"
        >
          <textPath href="#luna-emblem-arc" startOffset="0%">
            Twiggy Genie  Twiggy Genie  Twiggy Genie  
          </textPath>
        </text>
      </svg>

      {/* Precessing 3D geometric orbital wire sphere + L monogram */}
      <svg
        viewBox="0 0 140 140"
        className="absolute inset-[18%] w-[64%] h-[64%] text-[#dbe7d1]"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.15"
      >
        <circle cx="70" cy="70" r="52" strokeOpacity="0.86" />
        <g className="emblem-orbit-a">
          <ellipse cx="70" cy="70" rx="52" ry="22" transform="rotate(-24 70 70)" strokeOpacity="0.72" />
          <ellipse cx="70" cy="70" rx="22" ry="52" transform="rotate(-18 70 70)" strokeOpacity="0.64" />
        </g>
        <g className="emblem-orbit-b">
          <ellipse cx="70" cy="70" rx="52" ry="22" transform="rotate(32 70 70)" strokeOpacity="0.72" />
          <ellipse cx="70" cy="70" rx="22" ry="52" transform="rotate(38 70 70)" strokeOpacity="0.64" />
        </g>
        <ellipse cx="70" cy="70" rx="39" ry="44" transform="rotate(14 70 70)" strokeOpacity="0.42" />
        <text
          x="70"
          y="78"
          textAnchor="middle"
          fill="#f2f7ed"
          stroke="none"
          fontSize="26"
          fontWeight="700"
          transform="rotate(-12 70 70)"
          style={{ fontFamily: 'Plus Jakarta Sans, sans-serif' }}
        >
          T
        </text>
      </svg>
    </div>
  );
}

function PillarIcon({ icon }: { icon: 'leaf' | 'chef' | 'clock' }) {
  switch (icon) {
    case 'leaf':
      return <Leaf className="w-[20px] h-[20px] text-[#f4f7f0]" strokeWidth={1.9} />;
    case 'chef':
      return <ChefHat className="w-[20px] h-[20px] text-[#f4f7f0]" strokeWidth={1.9} />;
    case 'clock':
      return <Clock className="w-[20px] h-[20px] text-[#f4f7f0]" strokeWidth={1.9} />;
  }
}

export function Hero({
  landingPreview,
  onGetStarted,
  onExploreFeatures,
  onSelectSignatureDish,
}: HeroProps) {
  const [imgFailed, setImgFailed] = useState(false);
  const stageRef = useRef<HTMLDivElement>(null);
  const tiltRef = useRef<HTMLDivElement>(null);
  const sheenRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onScroll = () => {
      const node = stageRef.current;
      if (!node) return;
      const offset = Math.min(window.scrollY * 0.08, 42);
      node.style.setProperty('--hero-parallax-y', `${offset.toFixed(1)}px`);
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const handlePlatterPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== 'mouse') return;
    const container = e.currentTarget;
    const tilt = tiltRef.current;
    const sheen = sheenRef.current;
    if (!tilt) return;

    const rect = container.getBoundingClientRect();
    const px = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const py = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    const rx = (0.5 - py) * 18;
    const ry = (px - 0.5) * 20;

    tilt.style.setProperty('--platter-rx', `${rx.toFixed(2)}deg`);
    tilt.style.setProperty('--platter-ry', `${ry.toFixed(2)}deg`);

    if (sheen) {
      sheen.style.setProperty('--platter-mx', `${(px * 100).toFixed(1)}%`);
      sheen.style.setProperty('--platter-my', `${(py * 100).toFixed(1)}%`);
      sheen.style.setProperty('--platter-glow', '0.88');
    }
  };

  const handlePlatterPointerLeave = () => {
    const tilt = tiltRef.current;
    const sheen = sheenRef.current;
    if (tilt) {
      tilt.style.setProperty('--platter-rx', '0deg');
      tilt.style.setProperty('--platter-ry', '0deg');
    }
    if (sheen) {
      sheen.style.setProperty('--platter-glow', '0.3');
    }
  };

  return (
    <section
      id="home"
      className="relative hero-botanical-bg overflow-hidden pt-[84px] sm:pt-[92px] pb-12 sm:pb-16"
    >
      {/* Drifting ambient light pools */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -left-24 w-[520px] h-[520px] rounded-full bg-[radial-gradient(circle,rgba(82,148,46,0.28)_0%,rgba(34,74,18,0.08)_48%,transparent_72%)] blur-3xl ambient-orb-a"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute top-[18%] right-[-8%] w-[560px] h-[560px] rounded-full bg-[radial-gradient(circle,rgba(146,184,92,0.16)_0%,rgba(44,88,24,0.08)_45%,transparent_72%)] blur-3xl ambient-orb-b"
      />

      {/* Slowly drifting botanical ribbon backdrop matching the reference curves */}
      <svg
        viewBox="0 0 1440 860"
        fill="none"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 w-full h-full pointer-events-none opacity-55"
        aria-hidden="true"
      >
        <g className="ribbon-drift-a">
          <path
            d="M650 -60 C700 220, 945 295, 1135 168 C1275 74, 1385 118, 1495 275"
            stroke="#4c7a35"
            strokeWidth="36"
            strokeOpacity="0.18"
            strokeLinecap="round"
          />
          <path
            d="M770 55 C855 320, 1080 390, 1280 260 C1380 195, 1430 220, 1510 340"
            stroke="#446f2f"
            strokeWidth="20"
            strokeOpacity="0.14"
            strokeLinecap="round"
          />
        </g>
        <g className="ribbon-drift-b">
          <path
            d="M895 790 C1020 560, 1260 520, 1485 665"
            stroke="#3a6627"
            strokeWidth="44"
            strokeOpacity="0.19"
            strokeLinecap="round"
          />
        </g>
      </svg>

      {/* Delicate floating botanical motes & minimalist drifting leaf silhouettes */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 overflow-hidden"
      >
        {AMBIENT_MOTES.map((mote, index) => {
          const style: CSSProperties = {
            left: mote.left,
            top: mote.top,
            width: `${mote.size}px`,
            height: `${mote.size}px`,
            ['--mote-dur' as string]: mote.dur,
            ['--mote-delay' as string]: mote.delay,
            ['--mote-sway' as string]: mote.sway,
            ['--mote-opacity' as string]: mote.opacity,
          };
          return (
            <span
              key={index}
              style={style}
              className={`botanical-mote absolute rounded-full blur-[0.6px] ${
                mote.warm ? 'bg-[#e7d79d]' : 'bg-[#a9d08c]'
              }`}
            />
          );
        })}

        {DRIFTING_LEAVES.map((leaf, index) => {
          const style: CSSProperties = {
            left: leaf.left,
            top: leaf.top,
            width: `${leaf.size}px`,
            height: `${leaf.size}px`,
            ['--mote-dur' as string]: leaf.dur,
            ['--mote-delay' as string]: leaf.delay,
            ['--mote-sway' as string]: leaf.sway,
            ['--mote-opacity' as string]: leaf.opacity,
          };
          return (
            <svg
              key={index}
              viewBox="0 0 24 24"
              fill="none"
              style={style}
              className="botanical-leaf absolute text-[#a5ca89]"
            >
              <path
                d="M19 4C11.5 4 6 8.5 5 18c9.5-1 14-6.5 14-14Z"
                fill="currentColor"
                fillOpacity="0.45"
                stroke="currentColor"
                strokeOpacity="0.65"
                strokeWidth="1"
              />
            </svg>
          );
        })}
      </div>

      <div className="relative max-w-[1280px] mx-auto px-5 sm:px-8 lg:px-12">
        {/* Main Hero Split — keeps sushi platter to the right of the headline from 640px (sm) upward */}
        <div
          onPointerMove={handlePlatterPointerMove}
          onPointerLeave={handlePlatterPointerLeave}
          className="grid grid-cols-1 sm:grid-cols-12 items-center gap-6 sm:gap-2 md:gap-4 pt-3 sm:pt-5 lg:pt-6 pb-10 sm:pb-10 lg:pb-10"
        >
          {/* Left Copy Column */}
          <div className="sm:col-span-6 md:col-span-6 lg:col-span-6 relative z-10 flex flex-col items-start min-w-0">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg bg-white/[0.05] border border-white/[0.14] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] text-[12px] sm:text-[12.5px] lg:text-[13px] font-medium text-[#edf3e7] mb-4 sm:mb-5">
              <Flame
                className="w-3.5 h-3.5 text-[#f48b2d] fill-[#f48b2d] shrink-0"
                aria-hidden="true"
              />
              <span className="whitespace-nowrap">AI-powered food ordering</span>
            </div>

            <h1 className="font-display-serif text-[clamp(2.35rem,5.25vw,4.85rem)] font-semibold leading-[1.02] tracking-[-0.025em] text-[#f6f9f3] text-balance mb-4 sm:mb-5">
              Your cravings.
              <br />
              Your rules.
              <br />
              Your Genie.
            </h1>

            <p className="text-[14px] sm:text-[14.5px] lg:text-[16px] leading-[1.6] text-[#c7d4bd] max-w-[430px] mb-6 sm:mb-7">
              Tell Genie what you&apos;re craving, your budget, dietary needs,
              and delivery preferences. Built on a synthetic preview catalogue
              with simulated offers—Genie assists, you decide.
            </p>

            {landingPreview && (
              <p className="mb-4 text-sm text-[#c7d4bd]">Public landing preview. Genie sign-in and ordering are unavailable here.</p>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onGetStarted}
                className="inline-flex items-center justify-center gap-2.5 h-[44px] sm:h-[46px] lg:h-[50px] px-5 sm:px-6 lg:px-7 rounded-xl bg-white text-[#102209] hover:bg-[#e8f1e0] text-[13.5px] lg:text-[14.5px] font-semibold transition-all duration-200 hover:-translate-y-0.5 shadow-[0_14px_32px_rgba(0,0,0,0.3)] whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/80"
              >
                <span>{landingPreview ? 'Browse menu' : 'Get Started'}</span>
                <ArrowRight className="w-4 h-4" strokeWidth={2.2} />
              </button>

              <button
                type="button"
                onClick={onExploreFeatures}
                className="inline-flex items-center justify-center h-[44px] sm:h-[46px] lg:h-[50px] px-5 sm:px-6 lg:px-7 rounded-xl bg-[#273d1f]/80 hover:bg-[#324e28] border border-white/[0.15] shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] text-[#f2f6ee] text-[13.5px] lg:text-[14.5px] font-medium transition-all duration-200 hover:-translate-y-0.5 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
              >
                Our Features
              </button>
            </div>
          </div>

          {/* Right Sushi Visual Column with living 3D float + pointer tilt + parallax */}
          <div className="sm:col-span-6 md:col-span-6 lg:col-span-6 relative flex items-center justify-center sm:justify-end">
            {/* Soft breathing shadow directly beneath floating tray */}
            <div
              aria-hidden="true"
              className="platter-shadow-pulse pointer-events-none absolute bottom-[12%] left-1/2 -translate-x-1/2 w-[58%] h-[16%] rounded-full bg-black/65 blur-2xl"
            />

            <div
              ref={stageRef}
              className="platter-3d-stage relative w-full max-w-[360px] sm:max-w-[440px] md:max-w-[500px] lg:max-w-[590px] aspect-square flex items-center justify-center sm:-mr-6 md:-mr-8 lg:-mr-12"
            >
              {!imgFailed ? (
                <button
                  type="button"
                  onClick={onSelectSignatureDish}
                  aria-label="Inspect featured synthetic catalogue dish"
                  className="group relative w-full h-full flex items-center justify-center focus:outline-none focus-visible:ring-2 focus-visible:ring-white/50 rounded-3xl"
                >
                  <div ref={tiltRef} className="platter-3d-interactive w-full h-full flex items-center justify-center">
                    <div className="platter-float-loop relative w-full h-full flex items-center justify-center">
                      <img
                        src={HERO_SUSHI_IMAGE}
                        alt="Seven green nori-wrapped maki sushi rolls arranged on a warm light-wood tray"
                        referrerPolicy="no-referrer"
                        onError={() => setImgFailed(true)}
                        className="w-full h-full object-contain scale-[1.16] sm:scale-[1.2] hero-sushi-blend drop-shadow-[0_28px_42px_rgba(0,0,0,0.48)]"
                      />
                      {/* Moving subtle warm specular sheen */}
                      <div
                        ref={sheenRef}
                        aria-hidden="true"
                        className="platter-sheen pointer-events-none absolute inset-[8%] rounded-full mix-blend-screen"
                      />
                    </div>
                  </div>
                </button>
              ) : (
                <div className="w-[85%] h-[85%] rounded-3xl bg-[#183111] border border-white/10 flex flex-col items-center justify-center text-center p-8">
                  <span className="font-display-serif text-3xl text-white mb-2">
                    Twiggy Genie
                  </span>
                  <span className="text-sm text-[#c4d1ba]">
                    Sample visual from the synthetic catalogue
                  </span>
                </div>
              )}

              {/* Precessing circular geometric L emblem overlapping bottom-left of tray */}
              <div className="absolute bottom-1 left-2 sm:bottom-0 sm:-left-6 md:bottom-2 md:-left-8 lg:bottom-3 lg:-left-8 z-20">
                <CircularEmblem />
              </div>
            </div>
          </div>
        </div>

        {/* Three Feature Cards Row with tactile 3D pointer tilt */}
        <div
          id="features"
          className="scroll-mt-24 grid grid-cols-1 sm:grid-cols-3 gap-4 md:gap-5 lg:gap-6 pt-1 sm:pt-2"
        >
          {FEATURE_PILLARS.map((pillar) => (
            <Card3D
              key={pillar.id}
              maxTilt={6}
              className="rounded-2xl h-full"
            >
              <article
                className={`h-full rounded-2xl px-5 py-6 md:px-6 md:py-7 lg:px-7 lg:py-7 text-center flex flex-col items-center transition-colors duration-200 border ${
                  pillar.elevated
                    ? 'bg-gradient-to-b from-[#2b4d1f]/90 to-[#1e3715]/86 border-[#79ae5d]/30 card-sheen-elevated'
                    : 'bg-gradient-to-b from-[#1f3417]/82 to-[#162710]/80 border-white/[0.08] hover:border-white/[0.16] card-sheen'
                }`}
              >
                <div className="w-11 h-11 rounded-xl bg-white/[0.08] border border-white/[0.1] shadow-[inset_0_1px_0_rgba(255,255,255,0.1)] flex items-center justify-center mb-4">
                  <PillarIcon icon={pillar.icon} />
                </div>
                <h2 className="text-[16.5px] md:text-[18px] lg:text-[19px] font-semibold tracking-[-0.01em] text-[#f5f8f2] mb-2">
                  {pillar.title}
                </h2>
                <p className="text-[13px] md:text-[13.5px] lg:text-[14px] leading-[1.58] text-[#c2ceb9] max-w-[290px]">
                  {pillar.description}
                </p>
              </article>
            </Card3D>
          ))}
        </div>
      </div>
    </section>
  );
}
