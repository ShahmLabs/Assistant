package local.assistant.speaker;

import java.util.Arrays;

// The Side button starts a single recording, in 20 ms frames at 24 kHz.
final class RequestDetector {
    private final double[] baseline=new double[8];
    private final double[] recent=new double[34];
    private double noise=45, peak;
    private int frames, calibrated, voiced, lastVoice;
    private int start=-1;

    // Two 180 Hz high-pass stages for endpoint detection only. Keep filter
    // history across frames and leave enrollment and transcription audio intact.
    private double low, residual;
    double speechLevel(short[] samples,int count) {
        double total=0, band=0;
        for (int i=0;i<count;i++) {
            double sample=samples[i];
            low+=0.046*(sample-low);
            double high=sample-low;
            residual+=0.046*(high-residual);
            total+=sample*sample;
            band+=(high-residual)*(high-residual);
        }
        // Gusts can be loud even after filtering, but carry little speech-band energy.
        return total>0 && band<total*0.035 ? 1 : Math.sqrt(band/count);
    }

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
        if (start<0) return frames>=250;
        if (frames-lastVoice>=30) return true;
        recent[frames%recent.length]=rms;
        peak=Math.max(peak,rms);
        // The background may have risen since the initial calibration.
        if (frames-start<recent.length+19) return false;
        double[] tail=recent.clone();
        Arrays.sort(tail);
        return tail[3]>=85 && tail[30]<peak*0.45 && tail[30]<tail[3]*1.6;
    }

    private void detect(double rms) {
        double threshold=start<0 ? Math.max(105,noise*1.95) : Math.max(85,noise*1.45);
        if (rms>=threshold) {
            voiced++;
            if (start<0 && voiced>=3) start=Math.max(0,frames-19);
            if (voiced>=2) lastVoice=frames;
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
