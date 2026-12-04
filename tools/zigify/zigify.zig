// zigify: a Gotify-shaped fast command route for the phone test bridge.
//
// One job: receive bridge command JSON over HTTP on a token-checked POST,
// stamp _receivedMs (same field NtfyListener stamps before onCommand),
// and hand the command to the bridge.
//
// Two builds from this one source:
//  - Standalone exe (host testing): the handoff seam is an append-only
//    ndjson queue file. Env: ZIGIFY_TOKEN (required), ZIGIFY_PORT (8734),
//    ZIGIFY_BIND (0.0.0.0), ZIGIFY_QUEUE (./zigify-queue.ndjson).
//  - Android native library (zig build-lib -dynamic, aarch64-linux-android):
//    Kotlin's ZigifyBridge calls the JNI exports below. nativeStart runs
//    the same listener; accepted commands land in an in-memory queue that
//    nativeNext pops (blocking) on a Kotlin thread, which feeds
//    SteeringChannel.submit(command, "zigify").
//
// Transport security comes from the tailnet (WireGuard) when reached over
// it; the token header is the app-layer check, like the ntfy topic but a
// real header token instead of a URL secret. Minimal hand-rolled HTTP/1.1:
// the clients are ours (curl, scripts), so no full HTTP server surface.

const std = @import("std");

// ---------- shared core ----------

const Sink = struct {
    ctx: *anyopaque,
    write: *const fn (ctx: *anyopaque, bytes: []const u8) void,
};

fn tokenOk(given: ?[]const u8, want: []const u8) bool {
    const g = given orelse return false;
    if (g.len != want.len) return false;
    var diff: u8 = 0;
    for (g, want) |a, b| diff |= a ^ b;
    return diff == 0;
}

fn headerValue(headers: []const u8, name: []const u8) ?[]const u8 {
    var it = std.mem.splitSequence(u8, headers, "\r\n");
    while (it.next()) |line| {
        const colon = std.mem.indexOfScalar(u8, line, ':') orelse continue;
        const k = std.mem.trim(u8, line[0..colon], " ");
        if (std.ascii.eqlIgnoreCase(k, name)) {
            return std.mem.trim(u8, line[colon + 1 ..], " ");
        }
    }
    return null;
}

fn respond(stream: std.net.Stream, status: []const u8, body: []const u8) !void {
    var buf: [1024]u8 = undefined;
    const head = try std.fmt.bufPrint(&buf, "HTTP/1.1 {s}\r\ncontent-type: application/json\r\ncontent-length: {d}\r\nconnection: close\r\n\r\n", .{ status, body.len });
    try stream.writeAll(head);
    try stream.writeAll(body);
}

/// Validates a command body (JSON object with a string id, the same gate as
/// the other routes) and returns the stamped command, or an error label.
fn stampCommand(alloc: std.mem.Allocator, body: []const u8, out: []u8) ?[]const u8 {
    var parsed = std.json.parseFromSlice(std.json.Value, alloc, body, .{}) catch return null;
    defer parsed.deinit();
    if (parsed.value != .object) return null;
    const id_v = parsed.value.object.get("id") orelse return null;
    if (id_v != .string) return null;
    const ms = std.time.milliTimestamp();
    return std.fmt.bufPrint(out, "{{\"_receivedMs\":{d},{s}", .{ ms, body[1..] }) catch null;
}

fn handleConn(alloc: std.mem.Allocator, conn: std.net.Server.Connection, token: []const u8, sink: Sink) !void {
    defer conn.stream.close();
    const stream = conn.stream;

    var raw: [8192]u8 = undefined;
    var n: usize = 0;
    const hdr_end = while (true) {
        if (n >= raw.len) return error.HeadersTooLarge;
        const r = try stream.read(raw[n..]);
        if (r == 0) return error.Closed;
        n += r;
        if (std.mem.indexOf(u8, raw[0..n], "\r\n\r\n")) |idx| break idx + 4;
    };
    const head = raw[0..hdr_end];

    var lines = std.mem.splitSequence(u8, head, "\r\n");
    const req_line = lines.next() orelse return error.BadRequest;
    var parts = std.mem.splitScalar(u8, req_line, ' ');
    const method = parts.next() orelse return error.BadRequest;
    const target = parts.next() orelse return error.BadRequest;

    if (std.mem.eql(u8, method, "GET") and std.mem.eql(u8, target, "/health")) {
        try respond(stream, "200 OK", "{\"ok\":true,\"route\":\"zigify\"}");
        return;
    }
    if (!std.mem.eql(u8, method, "POST") or !std.mem.eql(u8, target, "/command")) {
        try respond(stream, "404 Not Found", "{\"error\":\"not found\"}");
        return;
    }
    if (!tokenOk(headerValue(head, "x-zigify-token"), token)) {
        try respond(stream, "401 Unauthorized", "{\"error\":\"bad token\"}");
        return;
    }

    const clen = if (headerValue(head, "content-length")) |v| std.fmt.parseInt(usize, v, 10) catch 0 else 0;
    if (clen == 0 or clen > 65536) {
        try respond(stream, "400 Bad Request", "{\"error\":\"bad length\"}");
        return;
    }

    var body_buf: [65536]u8 = undefined;
    var have: usize = n - hdr_end;
    if (have > 0) @memcpy(body_buf[0..have], raw[hdr_end..n]);
    while (have < clen) {
        const r = try stream.read(body_buf[have..clen]);
        if (r == 0) break;
        have += r;
    }
    const body = body_buf[0..clen];

    // The id is echoed in the response; read it before stamping.
    var id_buf: [128]u8 = undefined;
    var id_len: usize = 0;
    {
        var parsed = std.json.parseFromSlice(std.json.Value, alloc, body, .{}) catch {
            try respond(stream, "400 Bad Request", "{\"error\":\"not json\"}");
            return;
        };
        defer parsed.deinit();
        if (parsed.value != .object) {
            try respond(stream, "400 Bad Request", "{\"error\":\"not an object\"}");
            return;
        }
        const id_v = parsed.value.object.get("id") orelse {
            try respond(stream, "400 Bad Request", "{\"error\":\"missing id\"}");
            return;
        };
        if (id_v != .string) {
            try respond(stream, "400 Bad Request", "{\"error\":\"id not a string\"}");
            return;
        }
        id_len = @min(id_v.string.len, id_buf.len);
        @memcpy(id_buf[0..id_len], id_v.string[0..id_len]);
    }

    var out: [65536 + 40]u8 = undefined;
    const stamped = stampCommand(alloc, body, &out) orelse {
        try respond(stream, "400 Bad Request", "{\"error\":\"not json\"}");
        return;
    };
    sink.write(sink.ctx, stamped);

    var resp: [256]u8 = undefined;
    const payload = try std.fmt.bufPrint(&resp, "{{\"ok\":true,\"id\":\"{s}\",\"route\":\"zigify\"}}", .{id_buf[0..id_len]});
    try respond(stream, "200 OK", payload);
}

fn serveLoop(alloc: std.mem.Allocator, server: *std.net.Server, token: []const u8, sink: Sink) void {
    while (true) {
        const conn = server.accept() catch return;
        handleConn(alloc, conn, token, sink) catch |e| {
            std.debug.print("zigify: conn error {s}\n", .{@errorName(e)});
        };
    }
}

// ---------- standalone exe ----------

fn envOr(alloc: std.mem.Allocator, key: []const u8, fallback: []const u8) []const u8 {
    return std.process.getEnvVarOwned(alloc, key) catch fallback;
}

fn fileSinkWrite(ctx: *anyopaque, bytes: []const u8) void {
    const file: *std.fs.File = @ptrCast(@alignCast(ctx));
    file.writeAll(bytes) catch {};
    file.writeAll("\n") catch {};
}

pub fn main() !void {
    var gpa = std.heap.GeneralPurposeAllocator(.{}){};
    const alloc = gpa.allocator();

    const token = std.process.getEnvVarOwned(alloc, "ZIGIFY_TOKEN") catch {
        std.debug.print("zigify: ZIGIFY_TOKEN is required\n", .{});
        return error.MissingToken;
    };
    const port_s = envOr(alloc, "ZIGIFY_PORT", "8734");
    const port = std.fmt.parseInt(u16, port_s, 10) catch 8734;
    const bind = envOr(alloc, "ZIGIFY_BIND", "0.0.0.0");
    const queue_path = envOr(alloc, "ZIGIFY_QUEUE", "zigify-queue.ndjson");

    const addr = try std.net.Address.parseIp(bind, port);
    var server = try addr.listen(.{ .reuse_address = true });
    defer server.deinit();
    std.debug.print("zigify: listening on {s}:{d}, queue {s}\n", .{ bind, port, queue_path });

    var queue = try std.fs.cwd().createFile(queue_path, .{ .truncate = false });
    defer queue.close();
    try queue.seekFromEnd(0);

    serveLoop(alloc, &server, token, .{ .ctx = &queue, .write = fileSinkWrite });
}

// ---------- in-memory queue (library mode) ----------

var q_alloc: std.mem.Allocator = std.heap.page_allocator;
var q_mutex: std.Thread.Mutex = .{};
var q_cond: std.Thread.Condition = .{};
var q_items: std.ArrayList([]u8) = .empty;
var q_stopped: bool = false;

fn memSinkWrite(_: *anyopaque, bytes: []const u8) void {
    const copy = q_alloc.dupe(u8, bytes) catch return;
    q_mutex.lock();
    defer q_mutex.unlock();
    q_items.append(q_alloc, copy) catch {
        q_alloc.free(copy);
        return;
    };
    q_cond.signal();
}

fn queuePushReset() void {
    q_mutex.lock();
    defer q_mutex.unlock();
    q_stopped = false;
}

fn queueStop() void {
    q_mutex.lock();
    defer q_mutex.unlock();
    q_stopped = true;
    q_cond.broadcast();
}

fn queuePop() ?[]u8 {
    q_mutex.lock();
    defer q_mutex.unlock();
    while (q_items.items.len == 0) {
        if (q_stopped) return null;
        q_cond.wait(&q_mutex);
    }
    return q_items.orderedRemove(0);
}

// ---------- JNI surface ----------
// Indices verified against jni.h (JNINativeInterface_, 237 entries):
// NewStringUTF 167, GetStringUTFLength 168, GetStringUTFChars 169,
// ReleaseStringUTFChars 170. Only these three are used.

const JniEnv = opaque {};
const jobject = ?*opaque {};
const jstring = jobject;
const jint = i32;
const jboolean = u8;

const NewStringUTF = *const fn (env: *JniEnv, bytes: [*:0]const u8) callconv(.c) jstring;
const GetStringUTFChars = *const fn (env: *JniEnv, str: jstring, is_copy: ?*jboolean) callconv(.c) ?[*:0]const u8;
const ReleaseStringUTFChars = *const fn (env: *JniEnv, str: jstring, chars: [*:0]const u8) callconv(.c) void;

fn jniFn(env: *JniEnv, comptime idx: usize, comptime T: type) T {
    const table_ptr: *const *anyopaque = @ptrCast(@alignCast(env));
    const table: [*]const *anyopaque = @ptrCast(@alignCast(table_ptr.*));
    return @ptrCast(@alignCast(table[idx]));
}

var lib_server: ?std.net.Server = null;
var lib_thread: ?std.Thread = null;
var lib_token_buf: [256]u8 = undefined;
var lib_token_len: usize = 0;
var lib_state_buf: [96]u8 = undefined;
var lib_state_len: usize = 0;

fn setState(s: []const u8) void {
    lib_state_len = @min(s.len, lib_state_buf.len);
    @memcpy(lib_state_buf[0..lib_state_len], s[0..lib_state_len]);
}

fn libServe() void {
    var gpa = std.heap.GeneralPurposeAllocator(.{}){};
    const alloc = gpa.allocator();
    if (lib_server) |*srv| {
        serveLoop(alloc, srv, lib_token_buf[0..lib_token_len], .{ .ctx = undefined, .write = memSinkWrite });
    }
    setState("stopped");
}

export fn Java_com_aspectionstudios_testbridge_ZigifyBridge_nativeStart(env: *JniEnv, self: jobject, port: jint, token: jstring) callconv(.c) jboolean {
    _ = self;
    if (lib_thread != null) return 1;
    const getChars = jniFn(env, 169, GetStringUTFChars);
    const relChars = jniFn(env, 170, ReleaseStringUTFChars);
    const chars = getChars(env, token, null) orelse return 0;
    const t = std.mem.span(chars);
    lib_token_len = @min(t.len, lib_token_buf.len);
    @memcpy(lib_token_buf[0..lib_token_len], t[0..lib_token_len]);
    relChars(env, token, chars);
    if (port < 1 or port > 65535) return 0;
    const addr = std.net.Address.parseIp("0.0.0.0", @intCast(port)) catch return 0;
    lib_server = addr.listen(.{ .reuse_address = true }) catch {
        setState("listen failed");
        return 0;
    };
    queuePushReset();
    var buf: [64]u8 = undefined;
    setState(std.fmt.bufPrint(&buf, "listening on {d}", .{port}) catch "listening");
    lib_thread = std.Thread.spawn(.{}, libServe, .{}) catch {
        setState("thread failed");
        return 0;
    };
    return 1;
}

export fn Java_com_aspectionstudios_testbridge_ZigifyBridge_nativeNext(env: *JniEnv, self: jobject) callconv(.c) jstring {
    _ = self;
    const item = queuePop() orelse return null;
    defer q_alloc.free(item);
    // NUL-terminate a copy for NewStringUTF.
    const z = q_alloc.dupeZ(u8, item) catch return null;
    defer q_alloc.free(z);
    const newString = jniFn(env, 167, NewStringUTF);
    return newString(env, z.ptr);
}

export fn Java_com_aspectionstudios_testbridge_ZigifyBridge_nativeStop(env: *JniEnv, self: jobject) callconv(.c) void {
    _ = env;
    _ = self;
    queueStop();
    if (lib_server) |*srv| {
        srv.deinit();
        lib_server = null;
    }
    if (lib_thread) |t| {
        t.join();
        lib_thread = null;
    }
    setState("stopped");
}

export fn Java_com_aspectionstudios_testbridge_ZigifyBridge_nativeState(env: *JniEnv, self: jobject) callconv(.c) jstring {
    _ = self;
    const z = q_alloc.dupeZ(u8, lib_state_buf[0..lib_state_len]) catch return null;
    defer q_alloc.free(z);
    const newString = jniFn(env, 167, NewStringUTF);
    return newString(env, z.ptr);
}
