package local.assistant.speaker;

public class RequestDetectorCheck {
    private static void feed(RequestDetector detector, int count, double... levels) {
        for (int i=0; i<count; i++)
            if (detector.update(levels[i%levels.length])) throw new AssertionError("Premature endpoint");
    }

    private static RequestDetector speaking() {
        RequestDetector detector=new RequestDetector();
        feed(detector,12,45,58);
        feed(detector,45,250,560,700,490,140);
        return detector;
    }

    private static void gusts(boolean speech) {
        RequestDetector detector=new RequestDetector();
        short[] frame=new short[480];
        for (int i=0;i<250;i++) {
            for (int j=0;j<frame.length;j++) {
                double t=(i*480+j)*2*Math.PI/24000;
                double sample=(2000+1500*Math.sin(3*t))*Math.sin(60*t);
                if (speech && i>=15 && i<65) sample+=1200*Math.sin(620*t);
                frame[j]=(short)sample;
            }
            if (!detector.update(detector.speechLevel(frame,frame.length))) continue;
            if (speech && (i<93 || i>105)) throw new AssertionError("Wind endpoint "+i);
            if ((detector.clip(new byte[250*960])!=null)!=speech) throw new AssertionError("Wind classification");
            return;
        }
        throw new AssertionError("Wind kept microphone open");
    }

    public static void main(String[] args) {
        gusts(false);
        gusts(true);
        RequestDetector quiet=new RequestDetector();
        feed(quiet,249,40,55);
        if (!quiet.update(40) || quiet.clip(new byte[250*960])!=null) throw new AssertionError("Silence");
        RequestDetector mid=speaking();
        feed(mid,24,50);
        feed(mid,45,180,310,150,95,260);
        feed(mid,29,40);
        if (!mid.update(40)) throw new AssertionError("Missed end");
        RequestDetector clicks=speaking();
        for (int i=0;i<30;i++)
            if (clicks.update(i%10==4 ? 800 : 50)!=(i==29)) throw new AssertionError("Click");
        RequestDetector fan=speaking();
        for (int i=0;i<36;i++)
            if (fan.update(155+i%5*7)) {
                if (i<29) throw new AssertionError("Early cutoff");
                return;
            }
        throw new AssertionError("Steady noise");
    }
}
