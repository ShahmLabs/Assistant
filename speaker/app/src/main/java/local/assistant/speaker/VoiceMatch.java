package local.assistant.speaker;

import java.io.IOException;
import java.util.Arrays;

final class VoiceMatch {
    static final float MATCH=0.40f;
    private static final int SECOND=24000*2;

    // All positions are byte offsets in 24 kHz mono PCM16.
    static final class Endpoint {
        static final int WINDOW=SECOND;
        static final int STEP=SECOND*3/10;
        private int lastMatch, misses;

        int update(int end,float score) {
            if (score>=(lastMatch==0 ? MATCH : 0.32f)) {
                lastMatch=end;
                misses=0;
            } else if (lastMatch!=0 && ++misses>=3) {
                return lastMatch+SECOND/5;
            } else if (lastMatch==0 && end>=5*SECOND) {
                return end;
            }
            return 0;
        }
    }

    interface Scorer {
        float score(int offset,int bytes) throws IOException;
    }

    static byte[] select(byte[] pcm,Scorer scorer) throws IOException {
        int window=Math.min(pcm.length,2*SECOND);
        int span=pcm.length-window;
        int steps=(span+SECOND-1)/SECOND;
        int first=-1,end=0;
        float previous=0,weak=0;
        boolean gap=false;
        // Space windows evenly so the final vote isn't a near duplicate.
        for (int i=0;i<=steps;i++) {
            int offset=steps==0 ? 0 : (span/2*i/steps)*2;
            float score=scorer.score(offset,window);
            if (score>=MATCH) {
                if (gap) return null;
                if (weak!=0 && (previous+weak+score)/3<MATCH) return null;
                if (first<0) first=offset;
                end=offset+window;
                previous=score;
                weak=0;
            } else if (first>=0) {
                // Only bridge one borderline window between confident matches.
                if (weak!=0 || !(score>=0.32f)) gap=true;
                else weak=score;
            }
        }
        if (first<0) return null;
        if (first==0 && end==pcm.length) return pcm;
        return Arrays.copyOfRange(pcm,first,end);
    }
}
