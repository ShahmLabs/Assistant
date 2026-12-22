package local.assistant.speaker;

import java.util.Arrays;

// The Side button starts a single recording, in 20 ms frames at 24 kHz.
final class RequestDetector {
    private final double[] baseline=new double[8];
    private double noise=45;
    private int frames, calibrated, voiced, lastVoice;
    private int start=-1;

    boolean update(double rms) {
        frames++;
        if (calibrated<baseline.length) {
            if (rms>0) baseline[calibrated++]=rms;
            if (calibrated<baseline.length) return frames>=250;
            double[] sorted=baseline.clone();
            Arrays.sort(sorted);
            noise=Math.max(35,sorted[1]);
            // Preserve speech that started before the listening cue.
            if (sorted[6]>noise*1.9) {
                for (double level:baseline) detect(level);
            }
        } else {
            detect(rms);
        }
        return start<0 ? frames>=250 : frames-lastVoice>=30;
    }

    private void detect(double rms) {
        double threshold=start<0 ? Math.max(105,noise*1.95) : Math.max(85,noise*1.45);
        if (rms>=threshold) {
            if (start<0 && ++voiced>=3) start=Math.max(0,frames-19);
            lastVoice=frames;
        } else {
            voiced=0;
            if (start<0 || rms<noise) noise+=0.08*(rms-noise);
        }
    }

    byte[] clip(byte[] pcm) {
        if (start<0) return null;
        return Arrays.copyOfRange(pcm,Math.min(pcm.length,start*960),Math.min(pcm.length,(lastVoice+10)*960));
    }
}
