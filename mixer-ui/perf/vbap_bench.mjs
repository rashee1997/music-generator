import { vbap, mains } from '/home/user/music-generator/mixer-ui/web/js/layouts.js';
import fs from 'fs';
const L = JSON.parse(fs.readFileSync('/home/user/music-generator/references/data/presets/layouts/ambix_qa_36.json'));
const spk = mains({ speakers: L.speakers });
const bench = (n) => { const t = performance.now(); for (let i = 0; i < n; i++) vbap((i * 7.3) % 360 - 180, ((i * 3.1) % 120) - 60, spk); return (performance.now() - t) / n; };
bench(20); const per = bench(300);
console.log(`vbap on ${spk.length} speakers: ${per.toFixed(3)} ms/call; one 120 s path at 50 Hz = ${(120*50)} calls = ${(per*6000/1000).toFixed(2)} s; per minute of piece per moving part ${(per*3000/1000).toFixed(2)} s`);
const L2 = JSON.parse(fs.readFileSync('/home/user/music-generator/references/data/presets/layouts/itu_bs2051_system_j.json'));
const s2 = mains({ speakers: L2.speakers }); const t = performance.now(); for (let i = 0; i < 300; i++) vbap((i*7.3)%360-180, (i*3.1)%90-20, s2); console.log(`22.2 (${s2.length} spk): ${((performance.now()-t)/300).toFixed(3)} ms/call`);
