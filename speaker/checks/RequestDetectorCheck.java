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

    public static void main(String[] args) {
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
