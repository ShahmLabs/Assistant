package local.assistant.relay;

import android.bluetooth.*;
import android.content.Context;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

final class Link extends BluetoothGattCallback implements AutoCloseable {
    final CountDownLatch closed = new CountDownLatch(1);
    private final BlockingQueue<byte[]> events = new ArrayBlockingQueue<>(64);
    private final BlockingQueue<byte[]> frames = new ArrayBlockingQueue<>(256);
    private final Context context;
    Link(Context context) { this.context = context; }
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic battery, firmware, tx, rx;
    private boolean subscribed;
    private int packet = 20;
    @Override public void onMtuChanged(BluetoothGatt g, int mtu, int status) {
        if (status == BluetoothGatt.GATT_SUCCESS) packet = Math.min(244, mtu - 3);
        done(0, new byte[0]);
    }
    private int sequence;

    private void done(int status, byte[] data) {
        if (status != BluetoothGatt.GATT_SUCCESS || !events.offer(data)) closed.countDown();
    }
    @Override public void onConnectionStateChange(BluetoothGatt g, int status, int state) {
        if (state == BluetoothProfile.STATE_CONNECTED) done(status, new byte[0]);
        else if (state == BluetoothProfile.STATE_DISCONNECTED) closed.countDown();
    }
    @Override public void onServicesDiscovered(BluetoothGatt g, int status) { done(status, new byte[0]); }
    @Override public void onDescriptorWrite(BluetoothGatt g, BluetoothGattDescriptor d, int status) { done(status, new byte[0]); }
    @Override public void onCharacteristicWrite(BluetoothGatt g, BluetoothGattCharacteristic c, int status) { done(status, new byte[0]); }
    @Override public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic c, int status) {
        done(status, c.getValue() == null ? new byte[0] : c.getValue().clone());
    }
    @Override public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c) {
        if (c.equals(tx) && !frames.offer(c.getValue().clone())) closed.countDown();
    }

    private byte[] waitFor(BlockingQueue<byte[]> queue, int seconds) throws Exception {
        for (int i = 0; i < seconds * 4 && closed.getCount() != 0; i++) {
            byte[] data = queue.poll(250, TimeUnit.MILLISECONDS);
            if (data != null) return data;
        }
        throw new IOException("BLE link down or timed out");
    }
    private byte[] finish(boolean started) throws Exception {
        if (!started) throw new IOException("BLE operation unavailable");
        return waitFor(events, 10);
    }

    void connect(BluetoothDevice device) throws Exception {
        if (context.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) throw new SecurityException("Bluetooth permission missing");
        gatt = device.connectGatt(context, false, this, BluetoothDevice.TRANSPORT_LE);
        waitFor(events, 20);
        if (gatt.requestMtu(247)) waitFor(events, 8);
        finish(gatt.discoverServices());
        for (BluetoothGattService s : gatt.getServices()) {
            for (BluetoothGattCharacteristic c : s.getCharacteristics()) {
                switch (c.getUuid().toString()) {
                    case "00002a19-0000-1000-8000-00805f9b34fb": battery = c; break;
                    case "00002a28-0000-1000-8000-00805f9b34fb": firmware = c; break;
                    case "19ed82ae-ed21-4c9d-4145-228e61fe0000": tx = c; break;
                    case "19ed82ae-ed21-4c9d-4145-228e62fe0000": rx = c; break;
                }
            }
        }
        if (battery == null || firmware == null) throw new IOException("Missing Flipper services");
        finish(gatt.readCharacteristic(battery));
    }

    JSONObject query(String action) throws Exception {
        if (context.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) throw new SecurityException("Bluetooth permission missing");
        JSONObject result = new JSONObject();
        result.put("battery_percent", finish(gatt.readCharacteristic(battery))[0] & 255);
        result.put("firmware", new String(finish(gatt.readCharacteristic(firmware)), StandardCharsets.UTF_8).trim());
        if (!action.equals("health")) {
            if (!subscribed) {
                if (tx == null || rx == null || !gatt.setCharacteristicNotification(tx, true))
                    throw new IOException("No Flipper serial service");
                BluetoothGattDescriptor config = tx.getDescriptor(UUID.fromString("00002902-0000-1000-8000-00805f9b34fb"));
                config.setValue(BluetoothGattDescriptor.ENABLE_INDICATION_VALUE);
                finish(gatt.writeDescriptor(config));
                subscribed = true;
            }
            Storage.inspect(this, result, action.equals("inventory"));
        }
        return result;
    }

    int nextId() { return ++sequence; }
    void write(byte[] data) throws Exception {
        if (context.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) throw new SecurityException("Bluetooth permission missing");
        rx.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT);
        for (int start = 0; start < data.length; start += packet) {
            rx.setValue(Arrays.copyOfRange(data, start, Math.min(start + packet, data.length)));
            finish(gatt.writeCharacteristic(rx));
        }
    }
    byte[] receive() throws Exception { return waitFor(frames, 8); }

    @Override public void close() {
        closed.countDown();
        if (gatt != null && context.checkSelfPermission(android.Manifest.permission.BLUETOOTH_CONNECT)
                == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            gatt.disconnect();
            gatt.close();
        }
    }
}
