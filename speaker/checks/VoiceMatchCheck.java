package local.assistant.speaker;

import java.util.Arrays;

public class VoiceMatchCheck {
    private static void check(int seconds,int start,int end,float... scores) throws Exception {
        byte[] pcm=new byte[seconds*48000];
        for (int i=0;i<pcm.length;i++) pcm[i]=(byte)(i/48000);
        byte[] selected=VoiceMatch.select(pcm,(offset,bytes)->scores[offset/48000]);
        byte[] expected=end==0 ? null : Arrays.copyOfRange(pcm,start*48000,end*48000);
        if (!Arrays.equals(selected,expected)) throw new AssertionError(Arrays.toString(scores));
    }

    public static void main(String[] args) throws Exception {
        check(1,0,1,.41f);
        check(1,0,0,.39f);
        check(4,0,0,.1f,.2f,.1f);
        check(5,1,4,.1f,.6f,.5f,.1f);
        check(4,0,4,.55f,.35f,.51f);
        check(4,0,0,.41f,.33f,.41f);
        check(4,0,0,.6f,.1f,.6f);
        check(5,0,0,.6f,.35f,.35f,.6f);
    }
}
