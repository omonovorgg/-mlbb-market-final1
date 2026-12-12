import React from 'react';
import {
  AbsoluteFill,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {Audio} from '@remotion/media';

const FPS = 30;
const COLORS = {
  bg: '#050A17',
  panel: 'rgba(8, 18, 36, 0.92)',
  cyan: '#31E9FF',
  blue: '#4D8FFF',
  gold: '#FFC85A',
  purple: '#A77BFF',
  red: '#FF557B',
  green: '#55E7B5',
  white: '#F4F8FF',
  muted: '#A6B7D0',
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'};

const fadeUp = (frame, fps = FPS, delay = 0) => {
  const local = Math.max(0, frame - delay);
  const s = spring({frame: local, fps, config: {damping: 18, stiffness: 105, mass: 0.7}});
  return {opacity: interpolate(local, [0, 9], [0, 1], clamp), transform: \`translateY(\${interpolate(s, [0, 1], [56, 0])}px)\`};
};

const Frame = ({children, accent = COLORS.cyan, chapter = '', number = ''}) => {
  const f = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const scanX = interpolate(f, [0, durationInFrames], [-220, 2380], clamp);
  return (
    <AbsoluteFill style={{background: 'radial-gradient(ellipse at 13% 18%, rgba(0,155,218,.20), transparent 32%), radial-gradient(ellipse at 88% 82%, rgba(113,62,196,.17), transparent 35%), linear-gradient(150deg,#050A17 0%,#071326 55%,#030812 100%)', color: COLORS.white, fontFamily: 'Arial, sans-serif', overflow: 'hidden'}}>
      <AbsoluteFill style={{opacity: 0.22, backgroundImage: 'linear-gradient(rgba(70,130,180,.15) 1px, transparent 1px),linear-gradient(90deg,rgba(70,130,180,.15) 1px,transparent 1px)', backgroundSize: '84px 84px'}} />
      <div style={{position: 'absolute', left: scanX, top: 0, width: 3, height: 3840, background: \`linear-gradient(180deg, transparent, \${accent}88, transparent)\`, filter: 'blur(2px)', opacity: 0.55}} />
      <div style={{position: 'absolute', inset: 38, border: \`2px solid \${accent}44\`, borderRadius: 46, pointerEvents: 'none'}} />
      <div style={{position: 'absolute', top: 128, left: 150, right: 150, display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 18}}>
          <div style={{width: 18, height: 18, borderRadius: 6, background: accent, boxShadow: \`0 0 22px \${accent}\`}} />
          <div style={{fontSize: 26, letterSpacing: 4, color: '#B7C9DE', fontWeight: 800}}>MLBB / SMART COMEBACK</div>
        </div>
        <div style={{fontSize: 24, fontWeight: 800, letterSpacing: 3, color: accent}}>{number} {chapter}</div>
      </div>
      <div style={{position: 'absolute', top: 202, left: 150, right: 150, height: 7, borderRadius: 8, background: 'rgba(255,255,255,.10)', overflow: 'hidden'}}>
        <div style={{height: '100%', width: \`\${Math.max(3, 100 * f / durationInFrames)}%\`, background: \`linear-gradient(90deg,\${COLORS.cyan},\${COLORS.purple},\${COLORS.gold})\`, boxShadow: '0 0 18px rgba(49,233,255,.7)'}} />
      </div>
      {children}
      <div style={{position: 'absolute', bottom: 90, left: 150, right: 150, display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: '#7F93AE', fontSize: 18, letterSpacing: 2, fontWeight: 700}}>
        <span>GAMEPLAY TUSHUNTIRISHI</span>
        <span>MLBB • 2026</span>
      </div>
    </AbsoluteFill>
  );
};

const Title = ({children, size = 108, accent = COLORS.white, align = 'center', style = {}}) => (
  <div style={{fontSize: size, lineHeight: 1.02, fontWeight: 950, letterSpacing: -2, textAlign: align, color: accent, textShadow: '0 8px 34px rgba(0,0,0,.55)', ...style}}>{children}</div>
);

const Tag = ({children, accent = COLORS.cyan, style = {}}) => (
  <div style={{display: 'inline-flex', alignItems: 'center', justifyContent: 'center', padding: '14px 28px', borderRadius: 999, border: \`2px solid \${accent}88\`, background: \`\${accent}18\`, color: accent, fontSize: 24, fontWeight: 900, letterSpacing: 3, ...style}}>{children}</div>
);

const Card = ({children, accent = COLORS.cyan, style = {}}) => (
  <div style={{background: 'linear-gradient(145deg,rgba(13,29,53,.96),rgba(5,12,27,.96))', border: \`2px solid \${accent}66\`, borderRadius: 42, boxShadow: \`0 22px 65px rgba(0,0,0,.36),0 0 32px \${accent}18,inset 0 0 35px rgba(255,255,255,.025)\`, ...style}}>{children}</div>
);

const VideoPanel = ({file, top = 1570, height = 1080, accent = COLORS.cyan}) => (
  <div style={{position: 'absolute', top, left: 140, width: 1880, height, borderRadius: 48, overflow: 'hidden', border: \`3px solid \${accent}99\`, boxShadow: \`0 0 42px \${accent}2B,0 28px 70px rgba(0,0,0,.55)\`, background: '#01040A'}}>
    <OffthreadVideo src={staticFile(file)} muted volume={0} style={{width: '100%', height: '100%', objectFit: 'contain', background: '#01040A', filter: file === 'scene-01.mp4' ? 'grayscale(1) contrast(1.12) brightness(0.82)' : 'none'}} />
    <div style={{position: 'absolute', inset: 0, background: 'linear-gradient(180deg,rgba(3,8,18,.12),transparent 25%,transparent 70%,rgba(3,8,18,.28))'}} />
    <div style={{position: 'absolute', top: 22, left: 24, padding: '9px 16px', borderRadius: 14, background: 'rgba(2,8,18,.76)', color: accent, fontSize: 18, fontWeight: 900, letterSpacing: 2}}>HAQIQIY MATCH LAVHASI</div>
  </div>
);

const BottomCaption = ({children, accent = COLORS.cyan, top = 2890}) => (
  <Card accent={accent} style={{position: 'absolute', top, left: 170, right: 170, minHeight: 250, padding: '42px 58px', display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
    <div style={{fontSize: 48, lineHeight: 1.2, fontWeight: 800, textAlign: 'center', color: COLORS.white}}>{children}</div>
  </Card>
);

const SceneHook = () => {
  const f = useCurrentFrame();
  const pop = fadeUp(f, FPS, 3);
  return (
    <Frame number="01/07" chapter="HOOK" accent={COLORS.cyan}>
      <div style={{position: 'absolute', top: 450, left: 170, right: 170, ...pop}}>
        <Tag accent={COLORS.gold}>BIR XIL QAHRAMON • BIR XIL DAQIQA</Tag>
        <div style={{marginTop: 58}}>
          <Title size={146}>NEGA URONING</Title>
          <Title size={178} accent={COLORS.cyan} style={{marginTop: 18}}>YO‘QOLDI?</Title>
        </div>
      </div>
      <VideoPanel file="scene-01.mp4" top={1700} height={1058} accent={COLORS.red} />
      <BottomCaption accent={COLORS.gold} top={2920}>U seni eritib yuboryapti, sen esa unga tegolmaysan. Nega?</BottomCaption>
    </Frame>
  );
};

const CompareCard = ({left, right, accent, value, sub}) => (
  <Card accent={accent} style={{width: 790, minHeight: 395, padding: '44px 40px', textAlign: 'center'}}>
    <div style={{fontSize: 34, letterSpacing: 3, fontWeight: 900, color: accent}}>{left}</div>
    <div style={{fontSize: 112, fontWeight: 950, marginTop: 18, color: COLORS.white}}>{value}</div>
    <div style={{fontSize: 30, color: COLORS.muted, marginTop: 12}}>{sub}</div>
  </Card>
);

const SceneDeath = () => {
  const f = useCurrentFrame();
  const st = fadeUp(f, FPS, 6);
  return (
    <Frame number="02/07" chapter="ASL SABAB" accent={COLORS.gold}>
      <div style={{position: 'absolute', top: 390, left: 160, right: 160, ...st}}>
        <Title size={112}>O‘YIN URONINGNI</Title>
        <Title size={140} accent={COLORS.gold}>KESMAYDI!</Title>
      </div>
      <div style={{position: 'absolute', top: 990, left: 220, right: 220, display: 'flex', justifyContent: 'space-between', gap: 60, ...st}}>
        <CompareCard left="O‘LMAGAN" value="0" sub="o‘lim" accent={COLORS.green} />
        <CompareCard left="3 MARTA O‘LGAN" value="3" sub="o‘lim" accent={COLORS.red} />
      </div>
      <VideoPanel file="scene-02.mp4" top={1870} height={960} accent={COLORS.gold} />
      <BottomCaption accent={COLORS.cyan} top={2930}>Farq — iqtisodda. Sen orqada qolding.</BottomCaption>
    </Frame>
  );
};

const SceneFarm = () => {
  const f = useCurrentFrame();
  const pulse = 1 + 0.05 * Math.sin(f / 5);
  const count = Math.min(18, Math.floor(f / 21) + 1);
  return (
    <Frame number="03/07" chapter="YO‘QOTILGAN TEMPO" accent={COLORS.cyan}>
      <div style={{position: 'absolute', top: 390, left: 160, right: 160}}>
        <Title size={124}>O‘LIK VAQT</Title>
        <Title size={146} accent={COLORS.gold}>= 0 FARM</Title>
      </div>
      <div style={{position: 'absolute', top: 930, left: 0, right: 0, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 68}}>
        <Card accent={COLORS.red} style={{width: 620, height: 320, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column'}}>
          <div style={{fontSize: 28, color: COLORS.red, fontWeight: 900, letterSpacing: 4}}>SEN</div>
          <div style={{fontSize: 118, fontWeight: 950, transform: \`scale(\${pulse})\`}}>{String(count).padStart(2,'0')}s</div>
          <div style={{fontSize: 28, color: COLORS.muted}}>qayta tirilishni kutyapsan</div>
        </Card>
        <div style={{fontSize: 78, color: COLORS.gold, fontWeight: 950}}>VS</div>
        <Card accent={COLORS.green} style={{width: 620, height: 320, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column'}}>
          <div style={{fontSize: 28, color: COLORS.green, fontWeight: 900, letterSpacing: 4}}>RAQIB</div>
          <div style={{fontSize: 92, fontWeight: 950, color: COLORS.gold}}>+ GOLD</div>
          <div style={{fontSize: 28, color: COLORS.muted}}>minion + jungle + EXP</div>
        </Card>
      </div>
      <VideoPanel file="scene-03.mp4" top={1430} height={1120} accent={COLORS.cyan} />
      <BottomCaption accent={COLORS.gold} top={2780}>Sen taymer kutasan. U esa farm yig‘adi va kill uchun gold oladi.</BottomCaption>
    </Frame>
  );
};

const ItemSlot = ({number, active, accent}) => (
  <div style={{position: 'relative', width: 150, height: 150, borderRadius: 30, border: \`3px solid \${active ? accent : '#42516A'}\`, background: active ? \`linear-gradient(145deg,\${accent}33,#0A1426)\` : 'rgba(255,255,255,.035)', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: active ? \`0 0 30px \${accent}30\` : 'none'}}>
    <div style={{width: 54, height: 54, border: \`5px solid \${active ? accent : '#52647A'}\`, borderRadius: 17, transform: 'rotate(45deg)', opacity: active ? 1 : 0.4}} />
    <div style={{position: 'absolute', marginTop: 108, fontSize: 22, fontWeight: 900, color: active ? accent : '#708098'}}>{number}</div>
  </div>
);

const SceneItems = () => {
  const f = useCurrentFrame();
  return (
    <Frame number="04/07" chapter="ITEM FARQI" accent={COLORS.purple}>
      <div style={{position: 'absolute', top: 390, left: 130, right: 130}}>
        <Title size={116}>KAM GOLD</Title>
        <Title size={95} accent={COLORS.gold} style={{marginTop: 22}}>KECHIKKAN ITEM</Title>
        <Title size={116} accent={COLORS.red} style={{marginTop: 22}}>KAM URON</Title>
      </div>
      <div style={{position: 'absolute', top: 1150, left: 205, right: 205, display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
        <Card accent={COLORS.red} style={{width: 760, padding: 48}}>
          <div style={{fontSize: 34, textAlign: 'center', color: COLORS.red, fontWeight: 900, letterSpacing: 4}}>SEN</div>
          <div style={{display: 'flex', justifyContent: 'center', gap: 24, marginTop: 42}}>
            <ItemSlot number="1" active accent={COLORS.red}/><ItemSlot number="2" active accent={COLORS.red}/><ItemSlot number="3" active={false} accent={COLORS.red}/>
          </div>
          <div style={{fontSize: 32, textAlign: 'center', marginTop: 36, color: COLORS.muted}}>2 TA ITEM</div>
        </Card>
        <Card accent={COLORS.green} style={{width: 760, padding: 48}}>
          <div style={{fontSize: 34, textAlign: 'center', color: COLORS.green, fontWeight: 900, letterSpacing: 4}}>RAQIB</div>
          <div style={{display: 'flex', justifyContent: 'center', gap: 24, marginTop: 42}}>
            <ItemSlot number="1" active accent={COLORS.green}/><ItemSlot number="2" active accent={COLORS.green}/><ItemSlot number="3" active accent={COLORS.green}/>
          </div>
          <div style={{fontSize: 32, textAlign: 'center', marginTop: 36, color: COLORS.muted}}>3 TA ITEM</div>
        </Card>
      </div>
      <VideoPanel file="scene-04.mp4" top={1930} height={900} accent={COLORS.purple}/>
      <BottomCaption accent={COLORS.gold} top={2920}>Level va himoya ham farq qiladi. Mana damage tafovuti.</BottomCaption>
    </Frame>
  );
};

const TIPS = [
  {title:'XARITAGA QARA',body:'Raqib ko‘rinmay qolsa, yolg‘iz yurmagin.',detail:'HAR BIR NECHA SONIYADA',accent:COLORS.cyan,icon:'⌖'},
  {title:'TANK ORTIDA TUR',body:'Birinchi bo‘lib kirmagin. Ur, chekin, yana ur.',detail:'POZITSIYANI SAQLA',accent:COLORS.gold,icon:'⬡'},
  {title:'XAVFSIZ FARM',body:'Tirildingmi? Qasosga yugurma. Yaqin wave’ni ol.',detail:'AVVAL IQTISODNI TIKLA',accent:COLORS.green,icon:'◈'},
  {title:'HIMOYA ITEMI',body:'Raqib zarar turiga mos himoya buyumini tanla.',detail:'IMMORTALITY / WIND OF NATURE',accent:COLORS.purple,icon:'✦'},
  {title:'JAMOA BILAN QAYTAR',body:'Streakdagi raqibni birga tut. Bounty sharti bo‘lsa ustama gold ol.',detail:'YOLG‘IZ EMAS — JAMOA BO‘LIB',accent:COLORS.red,icon:'⚔'},
];

const SceneTips = () => {
  const f = useCurrentFrame();
  const index = Math.min(4, Math.floor(f / 144));
  const local = f - index * 144;
  const tip = TIPS[index];
  const anim = fadeUp(local, FPS, 0);
  return (
    <Frame number="05/07" chapter="QAYTISHNING 5 USULI" accent={tip.accent}>
      <div style={{position: 'absolute', top: 385, left: 160, right: 160}}>
        <Title size={118}>COMEBACK UCHUN</Title>
        <Title size={138} accent={COLORS.gold}>5 TA USUL</Title>
      </div>
      <VideoPanel file="scene-05.mp4" top={1230} height={1050} accent={tip.accent}/>
      <Card accent={tip.accent} style={{position: 'absolute', top: 2400, left: 180, right: 180, minHeight: 700, padding: '54px 75px', display: 'flex', flexDirection: 'column', justifyContent: 'center', ...anim}}>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
          <div style={{fontSize: 132, fontWeight: 950, color: tip.accent}}>{index + 1}</div>
          <Tag accent={tip.accent}>{tip.detail}</Tag>
        </div>
        <Title size={104} accent={COLORS.white} align="left" style={{marginTop: 28}}>{tip.title}</Title>
        <div style={{fontSize: 50, lineHeight: 1.23, color: COLORS.muted, marginTop: 36, fontWeight: 650}}>{tip.body}</div>
        <div style={{display: 'flex', gap: 18, marginTop: 50}}>
          {TIPS.map((t, i) => <div key={i} style={{height: 13, flex: 1, borderRadius: 20, background: i <= index ? t.accent : 'rgba(255,255,255,.13)'}} />)}
        </div>
      </Card>
    </Frame>
  );
};

const SceneComeback = () => {
  const f = useCurrentFrame();
  const glow = 0.6 + 0.4 * Math.sin(f / 13);
  return (
    <Frame number="06/07" chapter="COMEBACK" accent={COLORS.gold}>
      <div style={{position: 'absolute', top: 500, left: 150, right: 150}}>
        <Title size={124}>ORQADA QOLISH</Title>
        <Title size={132} accent={COLORS.gold} style={{marginTop: 24}}>MAG‘LUBIYAT EMAS</Title>
      </div>
      <VideoPanel file="scene-06.mp4" top={1500} height={1090} accent={COLORS.gold}/>
      <div style={{position: 'absolute', top: 2760, left: 230, right: 230, textAlign: 'center', opacity: glow}}>
        <div style={{fontSize: 55, fontWeight: 850, lineHeight: 1.25}}>Bitta to‘g‘ri jamoaviy jang hammasini o‘zgartirishi mumkin.</div>
        <Tag accent={COLORS.green} style={{marginTop: 46}}>SHOSHILMA. HISOBLAB KIR.</Tag>
      </div>
    </Frame>
  );
};

const SceneOutro = () => {
  const f = useCurrentFrame();
  const s = spring({frame: f, fps: FPS, config: {damping: 14, stiffness: 90}});
  return (
    <Frame number="07/07" chapter="SENING NAVBATING" accent={COLORS.cyan}>
      <div style={{position: 'absolute', top: 520, left: 140, right: 140}}>
        <Title size={116}>QAYSI USULNI</Title>
        <Title size={150} accent={COLORS.cyan} style={{marginTop: 22}}>UNUTASAN?</Title>
      </div>
      <VideoPanel file="scene-07.mp4" top={1430} height={1040} accent={COLORS.cyan}/>
      <Card accent={COLORS.gold} style={{position: 'absolute', top: 2660, left: 220, right: 220, padding: '70px 60px', textAlign: 'center', transform: \`scale(\${interpolate(s,[0,1],[0.92,1])})\`}}>
        <div style={{fontSize: 82, color: COLORS.gold, fontWeight: 950, letterSpacing: 2}}>IZOHGA YOZ!</div>
        <div style={{fontSize: 40, color: COLORS.muted, marginTop: 30}}>XARITA • FARM • JAMOA • HIMOYA</div>
      </Card>
      <div style={{position: 'absolute', top: 3480, left: 150, right: 150, textAlign: 'center', fontSize: 22, lineHeight: 1.5, color: '#A6B7D0'}}>
        Gameplay manbalari: @zaiba5186 • @gangga.tede • @tatsuyamlbb
        <br />@aldi.starlla.12 • @tpaing30
      </div>
    </Frame>
  );
};

export const MLBBExplainer = () => (
  <AbsoluteFill>
    <Sequence from={0} durationInFrames={150}><SceneHook/></Sequence>
    <Sequence from={150} durationInFrames={300}><SceneDeath/></Sequence>
    <Sequence from={450} durationInFrames={390}><SceneFarm/></Sequence>
    <Sequence from={840} durationInFrames={300}><SceneItems/></Sequence>
    <Sequence from={1140} durationInFrames={720}><SceneTips/></Sequence>
    <Sequence from={1860} durationInFrames={300}><SceneComeback/></Sequence>
    <Sequence from={2160} durationInFrames={180}><SceneOutro/></Sequence>
    <Audio src={staticFile('voice.mp3')} volume={1}/>
    <Audio src={staticFile('music.wav')} volume={0.17} loop/>
  </AbsoluteFill>
);
