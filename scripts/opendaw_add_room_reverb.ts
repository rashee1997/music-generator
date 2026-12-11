// OpenDAW in-app script: attach a Convolver (real room IR) to the "Room (send)" bus.
//
// How to run:
//   1. Import antigravity_theme.dawproject into openDAW (it already contains the room IR
//      as an audio resource and wires every stem's send to the "Room (send)" track).
//   2. Open openDAW -> Scripts -> New script, paste this file, run.
//   3. The script finds the IR sample already imported with the project, adds a Convolver
//      to the Room bus, loads the IR, and sets wet/dry. Call openInStudio() to apply.
//
// If the IR sample is not found (e.g. you exported without --embed), set IR_URL below to a
// reachable URL of the room IR wav and the script will fetch + import it.

const IR_NAME_HINT = "room_ir";          // matches the embedded IR filename
const ROOM_TRACK_LABEL = "Room (send)";
const IR_URL = "";                       // optional fallback URL

async function main() {
  const project = await openDAW.getProject();

  // --- find the Room bus -----------------------------------------------------
  const roomUnit = project.audioUnits.find((u) => u.label === ROOM_TRACK_LABEL);
  if (!roomUnit) {
    await openDAW.showInfo("Room bus not found",
      `No audio unit labelled "${ROOM_TRACK_LABEL}". Re-import the .dawproject with --web.`);
    return;
  }

  // --- find (or import) the room IR sample -----------------------------------
  let samples = await openDAW.listSamples();
  let irSample = samples.find((s) => s.name.toLowerCase().includes(IR_NAME_HINT));
  const G: any = globalThis as any;
  if (!irSample && IR_URL && typeof G.fetch === "function") {
    const res = await G.fetch(IR_URL);
    if (!res.ok) throw new Error(`fetch ${IR_URL} -> ${res.status}`);
    const buf = await res.arrayBuffer();
    let audioData: any = null;
    if (typeof G.WavFile !== "undefined") {
      audioData = G.WavFile.decodeFloats(buf);
    } else if (typeof G.AudioContext !== "undefined") {
      const ctx = new G.AudioContext();
      const audioBuffer = await ctx.decodeAudioData(buf.slice(0));
      audioData = G.AudioData.create(audioBuffer.sampleRate, audioBuffer.length, audioBuffer.numberOfChannels);
      for (let ch = 0; ch < audioBuffer.numberOfChannels; ch++) {
        audioData.frames[ch].set(audioBuffer.getChannelData(ch));
      }
      await ctx.close();
    }
    if (!audioData) throw new Error("no decoder available in this runtime");
    irSample = await openDAW.addSample(audioData, "room_ir");
  }
  if (!irSample) {
    await openDAW.showInfo("IR sample not found",
      "The room IR is not in the project's sample pool. Re-import with --embed, " +
      "or set IR_URL in the script and re-run.");
    return;
  }

  // --- add Convolver to the Room bus -----------------------------------------
  // avoid stacking multiple Convolvers
  const existing = roomUnit.audioEffects.find((e: any) => e.key === "Convolver") as any;
      const conv: any = existing ?? roomUnit.addAudioEffect("Convolver", {
    wet: -3.0,
    dry: -60.0,
    preDelay: 0.02,
    normalize: true,
    reverse: false,
  });
  conv.impulse = irSample;
  conv.label = "Room (engine IR)";

  await openDAW.showInfo("Done",
    `Convolver loaded with "${irSample.name}" on "${ROOM_TRACK_LABEL}". ` +
    "Adjust wet/dry on the device; sends are already wired at engine levels.");
  await project.openInStudio();
}

main().catch(async (e) => {
  await openDAW.showInfo("Error", String(e?.message ?? e));
});