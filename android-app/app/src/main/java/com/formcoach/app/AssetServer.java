package com.formcoach.app;

import android.content.res.AssetManager;

import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Loopback-only asset server. A real HTTP response lets WebView enable
 * crossOriginIsolated (COOP/COEP), which unlocks SharedArrayBuffer and
 * multi-threaded ORT WASM.
 */
public class AssetServer implements Runnable {
    private static final Map<String, String> MIME = new HashMap<>();
    static {
        MIME.put("html", "text/html; charset=utf-8");
        MIME.put("js", "application/javascript; charset=utf-8");
        MIME.put("mjs", "application/javascript; charset=utf-8");
        MIME.put("css", "text/css; charset=utf-8");
        MIME.put("json", "application/json");
        MIME.put("webmanifest", "application/manifest+json");
        MIME.put("wasm", "application/wasm");
        MIME.put("onnx", "application/octet-stream");
        MIME.put("mp4", "video/mp4");
        MIME.put("png", "image/png");
        MIME.put("svg", "image/svg+xml");
    }

    private final AssetManager assets;
    private final ServerSocket socket;
    private volatile boolean running = true;

    public AssetServer(AssetManager assets) throws IOException {
        this.assets = assets;
        this.socket = new ServerSocket(0, 0, InetAddress.getByName("127.0.0.1"));
    }

    public int port() {
        return socket.getLocalPort();
    }

    public void start() {
        Thread t = new Thread(this, "formcoach-assets");
        t.setDaemon(true);
        t.start();
    }

    public void stop() {
        running = false;
        try { socket.close(); } catch (IOException ignored) { }
    }

    @Override
    public void run() {
        while (running) {
            try (Socket client = socket.accept()) {
                handle(client);
            } catch (IOException ignored) {
                if (!running) return;
            }
        }
    }

    private void handle(Socket client) throws IOException {
        InputStream in = client.getInputStream();
        ByteArrayOutputStream head = new ByteArrayOutputStream();
        int b;
        while ((b = in.read()) != -1) {
            head.write(b);
            int n = head.size();
            if (n >= 4 && head.toByteArray()[n - 4] == '\r' && head.toByteArray()[n - 3] == '\n'
                    && head.toByteArray()[n - 2] == '\r' && head.toByteArray()[n - 1] == '\n') break;
            if (n > 16384) break;
        }
        String request = head.toString(StandardCharsets.ISO_8859_1.name());
        String first = request.split("\r\n")[0];
        String[] parts = first.split(" ");
        if (parts.length < 2) return;
        String path = URLDecoder.decode(parts[1].split("\\?")[0], StandardCharsets.UTF_8.name());
        String range = null;
        for (String line : request.split("\r\n")) {
            if (line.toLowerCase(Locale.ROOT).startsWith("range:")) range = line.substring(6).trim();
        }
        if (path.equals("/")) path = "/web/index.html";

        assetPath:
        {
            String asset = path.startsWith("/") ? path.substring(1) : path;
            try (InputStream is = assets.open(asset)) {
                byte[] data = readAll(is);
                String ext = asset.contains(".")
                        ? asset.substring(asset.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT) : "";
                String mime = MIME.containsKey(ext) ? MIME.get(ext) : "application/octet-stream";
                int start = 0, end = data.length - 1;
                boolean partial = false;
                if (range != null && range.startsWith("bytes=")) {
                    String[] rs = range.substring(6).split("-", -1);
                    try {
                        if (!rs[0].isEmpty()) start = Integer.parseInt(rs[0]);
                        if (rs.length > 1 && !rs[1].isEmpty()) end = Math.min(end, Integer.parseInt(rs[1]));
                        partial = start >= 0 && start <= end;
                    } catch (NumberFormatException ignored) { }
                }
                int len = end - start + 1;
                OutputStream out = new BufferedOutputStream(client.getOutputStream());
                StringBuilder h = new StringBuilder();
                h.append(partial ? "HTTP/1.1 206 Partial Content\r\n" : "HTTP/1.1 200 OK\r\n");
                h.append("Content-Type: ").append(mime).append("\r\n");
                h.append("Content-Length: ").append(len).append("\r\n");
                h.append("Accept-Ranges: bytes\r\n");
                h.append("Cache-Control: no-store\r\n");
                h.append("Cross-Origin-Opener-Policy: same-origin\r\n");
                h.append("Cross-Origin-Embedder-Policy: require-corp\r\n");
                h.append("Cross-Origin-Resource-Policy: same-origin\r\n");
                if (partial) h.append("Content-Range: bytes ").append(start).append("-").append(end)
                        .append("/").append(data.length).append("\r\n");
                h.append("Connection: close\r\n\r\n");
                out.write(h.toString().getBytes(StandardCharsets.ISO_8859_1));
                out.write(data, start, len);
                out.flush();
                return;
            } catch (IOException e) {
                OutputStream out = client.getOutputStream();
                String msg = "not found";
                out.write(("HTTP/1.1 404 Not Found\r\nContent-Type: text/plain\r\nContent-Length: "
                        + msg.length() + "\r\nConnection: close\r\n\r\n" + msg).getBytes(StandardCharsets.UTF_8));
                out.flush();
                return;
            }
        }
    }

    private static byte[] readAll(InputStream is) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[64 * 1024];
        int n;
        while ((n = is.read(buf)) != -1) bos.write(buf, 0, n);
        return bos.toByteArray();
    }
}
