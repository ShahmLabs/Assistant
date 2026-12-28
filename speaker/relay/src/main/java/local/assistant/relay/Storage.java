package local.assistant.relay;

import com.google.protobuf.CodedInputStream;
import com.google.protobuf.CodedOutputStream;
import org.json.*;
import java.io.*;
import java.util.*;

// Only PB_Storage.Info and List, with paths rooted at /ext and /ext/apps.
final class Storage {
    private final Link link;
    private final CodedInputStream input;
    private final Queue<String> directories = new ArrayDeque<>();
    private final List<String> apps = new ArrayList<>();
    private final JSONObject result;

    private Storage(Link link, JSONObject result) {
        this.link = link;
        this.result = result;
        input = CodedInputStream.newInstance(new InputStream() {
            byte[] chunk = new byte[0];
            int offset;
            @Override public int read() throws IOException {
                byte[] one = new byte[1];
                read(one, 0, 1);
                return one[0] & 255;
            }
            @Override public int read(byte[] bytes, int start, int length) throws IOException {
                if (offset == chunk.length) {
                    try { chunk = link.receive(); }
                    catch (Exception e) { throw new IOException(e); }
                    offset = 0;
                    if (chunk.length == 0) throw new EOFException();
                }
                int count = Math.min(length, chunk.length - offset);
                System.arraycopy(chunk, offset, bytes, start, count);
                offset += count;
                return count;
            }
        });
    }

    static void inspect(Link link, JSONObject result, boolean inventory) throws Exception {
        Storage session = new Storage(link, result);
        session.request(28, "/ext");
        if (!result.has("sd_bytes")) throw new IOException("Missing SD capacity");
        if (!inventory) return;
        session.request(7, "/ext");
        result.put("apps_directory", !session.directories.isEmpty());
        int count = 0;
        while (!session.directories.isEmpty()) {
            if (++count > 256) throw new IOException("Too many directories");
            session.request(7, session.directories.remove());
        }
        Collections.sort(session.apps);
        result.put("external_apps", new JSONArray(session.apps));
    }

    private void request(int field, String path) throws Exception {
        int id = link.nextId();
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        CodedOutputStream out = CodedOutputStream.newInstance(buf);
        out.writeString(1, path);
        out.flush();
        byte[] body = buf.toByteArray();
        buf.reset();
        out.writeUInt32(1, id);
        out.writeByteArray(field, body);
        out.flush();
        byte[] message = buf.toByteArray();
        buf.reset();
        out.writeByteArrayNoTag(message);
        out.flush();
        link.write(buf.toByteArray());
        boolean more;
        do {
            int size = input.readRawVarint32();
            if (size < 1 || size > 65536) throw new IOException("Invalid Flipper frame");
            CodedInputStream frame = CodedInputStream.newInstance(input.readRawBytes(size));
            int reply = 0;
            more = false;
            for (int tag; (tag = frame.readTag()) != 0;) {
                switch (tag) {
                    case 8: reply = frame.readUInt32(); break;
                    case 16: if (frame.readUInt32() != 0) throw new IOException("Storage request failed"); break;
                    case 24: more = frame.readBool(); break;
                    case 66: parse(path, frame.readByteArray(), false); break;
                    case 234: parse(path, frame.readByteArray(), true); break;
                    default: frame.skipField(tag);
                }
            }
            if (reply != id) throw new IOException("Unexpected Flipper response");
        } while (more);
    }

    private void parse(String path, byte[] bytes, boolean capacity) throws Exception {
        CodedInputStream body = CodedInputStream.newInstance(bytes);
        for (int tag; (tag = body.readTag()) != 0;) {
            if (capacity && tag == 8) result.put("sd_bytes", body.readUInt64());
            else if (capacity && tag == 16) result.put("free_bytes", body.readUInt64());
            else if (!capacity && tag == 10) {
                CodedInputStream file = CodedInputStream.newInstance(body.readByteArray());
                String name = "";
                boolean folder = false;
                for (int key; (key = file.readTag()) != 0;) {
                    if (key == 8) folder = file.readBool();
                    else if (key == 18) name = file.readStringRequireUtf8();
                    else file.skipField(key);
                }
                if (name.isEmpty() || name.contains("/") || name.contains("\\") || name.indexOf(0) >= 0
                        || name.equals(".") || name.equals("..")) throw new IOException("Invalid entry");
                if (path.equals("/ext") && !name.equals("apps")) continue;
                if (folder) directories.add(path + "/" + name);
                else if (name.endsWith(".fap")) apps.add(path + "/" + name);
            } else body.skipField(tag);
        }
    }
}
