package local.loopadb;

import android.content.Context;
import android.os.Build;

import org.bouncycastle.cert.jcajce.JcaX509CertificateConverter;
import org.bouncycastle.cert.jcajce.JcaX509v3CertificateBuilder;
import org.bouncycastle.operator.jcajce.JcaContentSignerBuilder;

import java.io.IOException;
import java.math.BigInteger;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.KeyPair;
import java.security.KeyPairGenerator;
import java.security.spec.PKCS8EncodedKeySpec;
import java.security.spec.X509EncodedKeySpec;
import java.util.Date;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

import javax.security.auth.x500.X500Principal;

import io.github.muntashirakon.adb.AdbConnection;
import io.github.muntashirakon.adb.android.AdbMdns;

final class LocalAdb {
    private static final String HOST = "127.0.0.1";
    private static final int PORT = 5555;

    static boolean listening() {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress(HOST, PORT), 500);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    private static KeyPair identity(Context context) throws Exception {
        Path dir = context.getNoBackupFilesDir().toPath();
        Path key = dir.resolve("adbkey");
        Path pub = dir.resolve("adbkey.pub");
        if (Files.exists(key) && Files.exists(pub)) {
            KeyFactory factory = KeyFactory.getInstance("RSA");
            return new KeyPair(factory.generatePublic(new X509EncodedKeySpec(Files.readAllBytes(pub))),
                    factory.generatePrivate(new PKCS8EncodedKeySpec(Files.readAllBytes(key))));
        }
        KeyPairGenerator generator = KeyPairGenerator.getInstance("RSA");
        generator.initialize(2048);
        KeyPair pair = generator.generateKeyPair();
        Files.write(key, pair.getPrivate().getEncoded());
        Files.write(pub, pair.getPublic().getEncoded());
        return pair;
    }

    private static int wirelessPort(Context context) throws InterruptedException, IOException {
        ArrayBlockingQueue<Integer> ports = new ArrayBlockingQueue<>(1);
        AdbMdns mdns = new AdbMdns(context, AdbMdns.SERVICE_TYPE_TLS_CONNECT, (host, port) -> {
            if (port > 0) ports.offer(port);
        });
        mdns.start();
        try {
            Integer port = ports.poll(4, TimeUnit.SECONDS);
            if (port == null) throw new IOException("Wireless debugging unavailable");
            return port;
        } finally {
            mdns.stop();
        }
    }

    // Only use the phone's own adbd. Discovery supplies the current TLS port, never the host.
    static AdbConnection create(Context context, int port) throws Exception {
        KeyPair pair = identity(context);
        X500Principal name = new X500Principal("CN=Loop ADB");
        var certificate = new JcaX509v3CertificateBuilder(name, BigInteger.ONE, new Date(0),
                new Date(4102444800000L), name, pair.getPublic())
                .build(new JcaContentSignerBuilder("SHA256withRSA").build(pair.getPrivate()));
        return AdbConnection.create(HOST, port, pair.getPrivate(),
                new JcaX509CertificateConverter().getCertificate(certificate), Build.VERSION.SDK_INT);
    }

    static synchronized boolean authorized(Context context, boolean prompt) throws InterruptedException {
        try (AdbConnection connection = create(context, PORT)) {
            connection.setDeviceName("Loop ADB");
            return connection.connect(prompt ? 45 : 3, TimeUnit.SECONDS, !prompt);
        } catch (InterruptedException e) {
            throw e;
        } catch (Exception e) {
            return false;
        }
    }

    static synchronized void setEnabled(Context context, boolean enable, boolean background) throws Exception {
        if (listening() == enable) return;
        int port = enable ? wirelessPort(context) : PORT;
        try (AdbConnection connection = create(context, port)) {
            connection.setDeviceName("Loop ADB");
            if (!connection.connect(background ? 2 : 30, TimeUnit.SECONDS, background)) {
                throw new IOException("ADB authorization timed out");
            }
            // adbd restarts as soon as the service opens. The stream may close without a reply.
            connection.open(enable ? "tcpip:" + PORT : "usb:");
        } catch (IOException e) {
            if (!awaitState(enable)) throw e;
            return;
        }
        if (!awaitState(enable)) throw new IOException("ADB did not restart");
    }

    private static boolean awaitState(boolean enabled) throws InterruptedException {
        for (int i = 0; i < 12; i++) {
            Thread.sleep(250);
            if (listening() == enabled) return true;
        }
        return false;
    }
}
