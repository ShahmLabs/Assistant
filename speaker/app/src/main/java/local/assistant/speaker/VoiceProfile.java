package local.assistant.speaker;

import android.content.Context;
import android.util.AtomicFile;
import com.k2fsa.sherpa.onnx.*;
import java.io.*;
import java.nio.*;

final class VoiceProfile {
    private static final int RATE=24000;
    private static final float MATCH=0.40f;
    private static SpeakerEmbeddingExtractor model;

    private static AtomicFile file(Context context) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(),"voice.profile"));
    }

    static boolean enrolled(Context context) { return file(context).getBaseFile().exists(); }

    static synchronized void remove(Context context) {
        file(context).delete();
        if (model!=null) model.release();
        model=null;
    }

    private static float[] normalize(float[] vector) throws IOException {
        float length=0;
        for (float value:vector) length+=value*value;
        if (!Float.isFinite(length) || length<1e-8f) throw new IOException("Invalid voice sample");
        float scale=(float)(1/Math.sqrt(length));
        for (int i=0;i<vector.length;i++) vector[i]*=scale;
        return vector;
    }

    private static float similarity(float[] a,float[] b) {
        if (a.length!=b.length) return -1;
        float score=0;
        for (int i=0;i<a.length;i++) score+=a[i]*b[i];
        return score;
    }

    private static float[] extract(Context context,byte[] pcm,int offset,int bytes) throws IOException {
        if (model==null) model=new SpeakerEmbeddingExtractor(context.getAssets(),
            new SpeakerEmbeddingExtractorConfig("wespeaker_en_voxceleb_resnet34_LM.onnx",2,false,"cpu"));
        float[] audio=new float[bytes/2];
        ShortBuffer input=ByteBuffer.wrap(pcm,offset,bytes).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer();
        for (int i=0;i<audio.length;i++) audio[i]=input.get()/32768f;
        OnlineStream stream=model.createStream();
        try {
            stream.acceptWaveform(audio,RATE);
            stream.inputFinished();
            if (!model.isReady(stream)) throw new IOException("Short voice sample");
            return normalize(model.compute(stream));
        } finally { stream.release(); }
    }

    static synchronized float[] sample(Context context,byte[] pcm,float[] first) throws IOException {
        if (pcm.length<RATE*3) return null;
        float[] voice=extract(context,pcm,0,pcm.length);
        return first==null || similarity(first,voice)>=MATCH ? voice : null;
    }

    static synchronized void save(Context context,float[][] voices) throws IOException {
        float[] mean=new float[voices[0].length];
        for (float[] voice:voices)
            for (int i=0;i<mean.length;i++) mean[i]+=voice[i];
        normalize(mean);
        ByteBuffer data=ByteBuffer.allocate(mean.length*4);
        for (float value:mean) data.putFloat(value);
        AtomicFile target=file(context);
        FileOutputStream out=target.startWrite();
        try {
            out.write(data.array());
            target.finishWrite(out);
        } catch (IOException error) {
            target.failWrite(out);
            throw error;
        }
    }

    static synchronized boolean accepts(Context context,byte[] pcm) throws IOException {
        if (!enrolled(context)) return true;
        FloatBuffer data=ByteBuffer.wrap(file(context).readFully()).asFloatBuffer();
        float[] owner=new float[data.remaining()];
        data.get(owner);
        // Reject the entire turn when another speaker takes over mid-request.
        int window=Math.min(pcm.length,4*RATE);
        for (int offset=0;;offset=Math.min(offset+3*RATE,pcm.length-window)) {
            if (!(similarity(owner,extract(context,pcm,offset,window))>=MATCH)) return false;
            if (offset+window==pcm.length) return true;
        }
    }
}
