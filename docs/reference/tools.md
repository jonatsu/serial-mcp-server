# Tools Reference

Every tool returns one JSON object as a single text content block. Success is `{ "ok": true, ... }`. Failure is\
`{ "ok": false, "error": { "code": "...", "message": "..." } }`, and [Errors](#errors) lists every code. A call whose\
arguments fail the tool's input schema, such as one that leaves out a required argument, is rejected by the MCP SDK\
before the tool runs, and that rejection does not use this format.

Tool names here use dots, as in `serial.open`. When `SERIAL_MCP_TOOL_SEPARATOR` is set, the server replaces the dots in\
every tool name, plugin tools included, and in the tool names that its messages and hints mention.

The sections are [Serial Core](#serial-core), [Port Log](#port-log), [Scripts](#scripts),\
[Introspection](#introspection), [Protocol Specs](#protocol-specs), [Tracing](#tracing), [Plugins](#plugins), and\
[Errors](#errors). Limits that no variable changes, such as the read size cap, are in\
[Fixed limits](configuration.md#fixed-limits).

Built-in tools provide MCP tool annotations so clients can classify their behavior. These are hints; each client\
decides whether to use a tool automatically or request approval. Serial read tools consume the shared buffer, so they\
are not marked read-only. Plugin tools keep the annotations supplied by their authors.

---

## Serial Core

### serial.list_ports

List available serial ports on the system.

```json
{}
```

Returns:

```json
{
  "ok": true,
  "message": "Found 2 serial port(s).",
  "ports": [
    {
      "device": "/dev/ttyUSB0",
      "name": "ttyUSB0",
      "description": "USB Serial",
      "hwid": "USB VID:PID=1234:5678",
      "vid": "0x1234",
      "pid": "0x5678",
      "serial_number": "ABC123",
      "manufacturer": "FTDI",
      "product": "FT232R"
    }
  ],
  "count": 2
}
```

Each entry always has `device`, `description`, and `hwid`. The fields `name`, `vid`, `pid`, `serial_number`,\
`manufacturer`, `product`, and `location` appear only when the platform reports a value. `vid` and `pid` are hex\
strings such as `"0x1234"`.

### serial.open

Open a serial port connection. Returns a `connection_id` for use with other tools. Defaults are 115200 baud, 8N1,\
`\r\n` line terminator.

```json
{
  "port": "/dev/ttyUSB0",
  "baudrate": 115200,
  "bytesize": 8,
  "parity": "N",
  "stopbits": 1,
  "timeout_ms": 200,
  "write_timeout_ms": 200,
  "inter_char_delay_ms": 0,
  "chunk_size": 0,
  "chunk_delay_ms": 0,
  "encoding": "utf-8",
  "newline": "\r\n"
}
```

Only `port` is required. All other parameters have defaults.

| Argument | Valid values |
| -- | -- |
| `bytesize` | 5, 6, 7, or 8 |
| `parity` | `N`, `E`, `O`, `M`, or `S` |
| `stopbits` | 1, 1.5, or 2 |
| `timeout_ms`, `write_timeout_ms` | 0 or more |
| `encoding` | A text codec; `hex` is not one |

Any other value returns `invalid_params`. A port that this server already holds open returns `already_open`, and a\
port that the operating system cannot open returns `io_error`. When the server already holds\
`SERIAL_MCP_MAX_CONNECTIONS` connections, the open returns `limit_reached` without touching the port. Opens still in\
progress count toward the limit.

`exclusive` defaults to `true`. pyserial then takes a non-blocking `flock` lock on the port, so another program that\
also locks the port cannot open it, and this open fails with `io_error` when another process holds the lock. The lock\
is advisory: a program that does not check it can still open the port. With `false`, the port opens shared, and\
another program can open it while this server holds it. A person shares the port through the\
[mirror](../how-to/share-a-port.md) instead, which works with the lock. The `already_open` check knows only this\
server's own connections.

`timeout_ms` is the default wait of `serial.read`, `serial.readline`, and `serial.read_until` on this connection, and\
`0` makes them return only what is already buffered. It does not set the port's own read timeout: the server fixes that\
at 200 ms, so its reader thread never spins and stops promptly.

Set `inter_char_delay_ms` from 0 to 1000 to pause between transmitted characters. The default is `0` (no pacing). This\
connection setting applies to `serial.write` and writes forwarded through a read/write PTY mirror. Alternatively, set\
both `chunk_size` and `chunk_delay_ms` to positive values to pause after each chunk drains. Only one pacing mode may be\
active. Both chunk settings default to `0`.

Set `log` to `true` to record the bytes on the wire in a port log, and `log_formats` to choose the file formats.\
Passing `log_formats` alone also enables logging, and `log: false` disables it whatever the environment says. The\
formats are:

| Format | Extension | Content |
| -- | -- | -- |
| `text` | `txt` | Received bytes written unchanged, so lines split where the device sent newlines. Default. |
| `jsonl` | `jsonl` | One JSON object per received or transmitted chunk, plus control events. |
| `lines` | `lines.jsonl` | One JSON object per newline-terminated line in each direction, stamped when the line's first byte arrived. The text omits the trailing `\r\n` or `\n`. |
| `raw` | `bin` | Received bytes only, byte-exact, for replay and binary diffing. |

A `lines` entry looks like\
`{"ts": "2026-10-08T12:00:00.123456Z", "t": 1.234567, "dir": "rx", "text": "U-Boot 2024.01"}`. A line with no newline\
after 500 ms of silence is written with `"partial": true`, so a prompt such as `=> ` still appears. Bytes that arrive\
later on the same line start a new entry with `"continued": true`, so joining a partial entry with its continuations\
restores the line. A `mark` event written by the log tools keeps its place between lines.

Long lines also produce partial records at 64 KiB of pending bytes per direction, even when output never pauses.\
Size flushes carry decoder state into the next segment and retain a trailing CR until the next segment, preserving\
multibyte characters and CRLF. Decoder carry is separately limited to 64 KiB per direction; an encoded sequence that\
fills that limit is finalized with replacement. Idle flushes, markers, newlines, and log close finalize pending\
decoding with replacement. An encoding change flushes pending text with the previous encoding first. These limits\
bound retained input, not the exact Python heap or the size of decoded JSON records.

Set `log_text_timestamps` to `elapsed` or `system` to prefix each line of the `text` log in the style of `grabserial`,\
a serial capture tool by Tim Bird: `[<time> <delta>] `, stamped when the line's first byte arrives. With `elapsed`,\
`<time>` is seconds since the first received byte; with `system` it is the UTC wall-clock time. `<delta>` is seconds\
since the previous line, and both numbers have six decimal places. The default is `off`, so the `text` file holds\
exactly the received bytes. Transmitted bytes never appear in the `text` file.

The agent never chooses the directory or file names. Files go to `SERIAL_MCP_LOG_DIR` (default `.serial_mcp/logs/`) and\
are named `serial-mcp-log-<DDMMYYYY>-<HHMM>[-<n>].<extension>` in local time; all formats of one log share the name.\
Files are created with mode `0600`, because a console log can capture passwords. If the log cannot be started, the port\
is closed and the call returns `log_failed`. The server never deletes log files or script result files, and each\
`serial.script.run` adds a result file and, when the connection has no active log, a port log. Point\
`SERIAL_MCP_LOG_DIR` at a directory you clean. The server does not rotate log files. A `jsonl` entry looks like this:

```json
{
  "ts": "2026-10-08T12:00:00.123456Z",
  "t": 1.234567,
  "dir": "tx",
  "source": "mcp",
  "len": 3,
  "hex": "6c730a",
  "text": "ls\n"
}
```

The `source` of a `tx` entry is `mcp` or `mirror`; an `rx` entry has no `source`. Other entries have an `event` field\
instead of `dir`: `open`, `close`, `dtr`, `rts`,\
`flush`, `configure`, `mark`, `buffer_drop`, `send_file_start`, `send_file_end`, `script_start`, `script_end`,\
`log_overflow` and `log_admission_failed`. If admission exceeds its payload, entry, or metadata limit, the log drops\
whole new data or observational events rather than block the port. `serial.log.status` and `serial.log.stop` report\
`dropped_bytes`, `dropped_entries`, and `dropped_events`. The formats record the drop differently. The `jsonl` and\
`lines` files get `log_overflow` events with byte, entry, and event loss counts. The `text` file gets a\
`--- serial-mcp: <n> bytes not logged ---` line, with an event-loss count when relevant. An admission failure adds a\
`log_admission_failed` event in JSONL and lines files, and a diagnostic marker in text. The `raw` file records nothing,\
so a gap in it is silent; check the loss counters and `admission_error`. When logging, the response and\
`serial.connection_status` include `log`, with the `formats` and the `files` paths. A port log holds everything on the\
wire, including passwords typed into a console and any terminal control sequences the device sends. Treat the files as\
sensitive, and view them with a pager that does not interpret escape sequences. `serial.open` also rejects an\
`encoding` that is not a text codec, such as `hex`.

Returns:

```json
{
  "ok": true,
  "message": "Opened /dev/ttyUSB0 at 115200 baud.",
  "connection_id": "s1a2b3c4",
  "config": {
    "port": "/dev/ttyUSB0",
    "baudrate": 115200,
    "bytesize": 8,
    "parity": "N",
    "stopbits": 1,
    "timeout_ms": 200,
    "write_timeout_ms": 200,
    "inter_char_delay_ms": 0,
    "chunk_size": 0,
    "chunk_delay_ms": 0,
    "encoding": "utf-8",
    "newline": "\r\n"
  },
  "mirror": {
    "pty_path": "/dev/pts/3",
    "link": "/tmp/serial-mcp0",
    "mode": "ro",
    "state": "active",
    "failure_reason": null,
    "pending_bytes": 0,
    "undelivered_bytes": 0
  }
}
```

The `mirror` field is only present when `SERIAL_MCP_MIRROR` is set to `ro` or `rw`. It also includes `state`\
(`active`, `failed`, or `closed`), `failure_reason` (null while healthy), `pending_bytes`, and `undelivered_bytes`.\
A failed mirror retains its historical path and link in metadata; neither is attachable. See\
[when the mirror stops](../how-to/share-a-port.md#when-the-mirror-stops) for recovery, and\
[Fixed limits](configuration.md#fixed-limits) for the output limit.

### serial.close

Close a serial port connection and release the port. If a script run is active on the connection, the server cancels it\
first and waits up to five seconds for it to stop; it closes the connection even if the run has not stopped by then.\
The server also stops the connection's port log.

```json
{
  "connection_id": "s1a2b3c4"
}
```

Returns `{ "ok": true, "message": "Closed /dev/ttyUSB0.", "connection_id": "s1a2b3c4", "port": "/dev/ttyUSB0" }`.

### serial.connection_status

Check whether a serial connection is still open and return its configuration.

```json
{
  "connection_id": "s1a2b3c4"
}
```

Returns:

```json
{
  "ok": true,
  "message": "/dev/ttyUSB0 is open.",
  "connection_id": "s1a2b3c4",
  "is_open": true,
  "config": {
    "port": "/dev/ttyUSB0",
    "baudrate": 115200,
    "...": "..."
  },
  "opened_at": 1700000000.0,
  "last_seen_ts": 1700000050.0,
  "buffered_bytes": 0,
  "dropped_bytes": 0
}
```

`opened_at` is the time the connection opened, and `last_seen_ts` is the time of the last successful call on it, both\
in seconds since the Unix epoch. `config` has the same shape as the `config` of the `serial.open` result. The result\
includes `mirror` when the mirror is configured, including its failure state, and `log` when logging.

`dropped_bytes` counts received bytes the 1 MiB read buffer discarded because nothing read them in time. A value above\
zero means earlier output is lost, so read more often. Each drop also records a `buffer_drop` event in the port log.

### serial.configure

Change write pacing, text encoding, or the newline of an open connection without reopening it. Reopening can toggle DTR\
and RTS and reset the device, so use this tool instead.

```json
{
  "connection_id": "s1a2b3c4",
  "chunk_size": 16,
  "chunk_delay_ms": 20,
  "newline": "\r\n"
}
```

Pass at least one of `inter_char_delay_ms`, `chunk_size`, `chunk_delay_ms`, `encoding`, and `newline`. `newline` must\
be a non-empty string, and `encoding` must be a text codec. The pacing arguments replace the whole pacing mode, as a\
per-write override on `serial.write` does, so `{"inter_char_delay_ms": 8}` also clears any chunk pacing and\
`{"inter_char_delay_ms": 0}` turns pacing off. The server validates every argument first; an invalid one returns\
`invalid_params` and leaves the connection unchanged.

A change applies to writes submitted afterwards, including PTY mirror input. Writes already submitted keep their\
settings. A new `newline` becomes the default terminator for `serial.readline` and for `append_newline` on\
`serial.write`.

Returns `{ "ok": true, "message": "Configured /dev/ttyUSB0.", "config": { ... } }`. `config` has the same shape as the\
`config` of the `serial.open` result and shows the settings in force after the change.

### serial.read

Read up to `nbytes` from a serial port. Returns as soon as any bytes are buffered, or an empty result once the read\
timeout passes.

```json
{
  "connection_id": "s1a2b3c4",
  "nbytes": 256,
  "timeout_ms": 500,
  "as": "text"
}
```

Only `connection_id` is required. `nbytes` defaults to 256, and `timeout_ms` defaults to the connection's read timeout.\
`as` can be `"text"` (default), `"hex"`, or `"base64"`. An `nbytes` above 1 MiB is clamped to 1 MiB with no error, so\
check `n_read` in the reply. The bytes that the call does not return stay buffered.

Returns:

```json
{
  "ok": true,
  "message": "Read 12 byte(s) from /dev/ttyUSB0.",
  "n_read": 12,
  "data": "Hello world\n",
  "format": "text",
  "encoding": "utf-8"
}
```

`encoding` appears only for `"text"`. Text decodes with replacement on each call, so an invalid byte, or a multi-byte\
character split between two reads, becomes U+FFFD. `hex` and `base64` are exact. `serial.readline` and\
`serial.read_until` return the same shape.

All three read tools take `tail_bytes`, a non-negative integer. With it, the call reads as usual but returns only the\
last `tail_bytes` of what it read, and the reply adds `n_omitted`, the bytes read but not returned; `n_read` still\
counts every byte read. The omitted bytes are consumed. `0` returns only the counts. Use it to wait through a long\
output, such as a boot log, without a reply too large for the client. The tail is cut in bytes before decoding, so its\
first character can be U+FFFD. With logging on, the port log keeps every byte.

```json
{
  "connection_id": "s1a2b3c4",
  "delimiter": "login:",
  "max_bytes": 1048576,
  "tail_bytes": 512
}
```

To drop buffered output instead of reading it, use [`serial.flush`](#serialflush) with `"what": "input"`.

### serial.write

Write data to a serial port.

```json
{
  "connection_id": "s1a2b3c4",
  "data": "AT+VERSION",
  "append_newline": true
}
```

- `as`: `"text"` (default), `"hex"`, or `"base64"`: how to interpret the `data` string
- `encoding`: text encoding for this call only. The default is the connection's encoding.
- `append_newline`: append the connection's newline (`\r\n` by default) after data
- `newline`: the newline that `append_newline` sends, for this call only
- `inter_char_delay_ms`: optional delay between transmitted characters, from 0 to 1000 milliseconds.
- `chunk_size` and `chunk_delay_ms`: optional positive byte count and delay in milliseconds, up to 1000 ms. Both must\
  be set to use chunk pacing.

A write uses the connection's pacing settings unless it specifies any pacing option. A per-write option replaces the\
complete connection pacing mode. Set `inter_char_delay_ms` to `0` on a write to disable pacing for that call. Character\
and chunk pacing cannot both be active.

For example, `{"connection_id": "s1a2b3c4", "data": "AT+VERSION", "chunk_size": 4, "chunk_delay_ms": 8}` writes at most\
four bytes per chunk, with an 8 ms pause after each drained chunk except the last.

`bytes_written` counts bytes accepted by the host serial layer. It does not confirm that the receiving device got them.\
A delay of 8 ms per character can help receivers that overrun during long writes, at the cost of longer write times.

Returns `{ "ok": true, "message": "Wrote 12 byte(s) to /dev/ttyUSB0.", "bytes_written": 12 }`.

Text that the encoding cannot represent is replaced, usually with `?`, and not rejected. Data in `hex` form that is not\
valid hex, and data in `base64` form that cannot be decoded, return `invalid_value`. The base64 decoder skips\
characters outside the base64 alphabet instead of rejecting them.

Writes to one connection run in order on a single writer thread, so concurrent writes and mirror input never interleave\
within a payload. If the connection closes while a write is queued, the call returns the error code\
`connection_closed`. If a write stops early because `serial.flush` discarded it, or because the connection closed\
mid-write, the call returns the error code `write_aborted` and a `bytes_written` count. Cancelling the request stops a\
paced write between segments and returns no result.

A paced write is rejected with `invalid_params` before any byte is sent when its estimated duration exceeds\
`SERIAL_MCP_MAX_WRITE_SECONDS` (default 60). The estimate is the larger of the pauses between segments (the number of\
segments times the delay) and the time the bytes take on the wire at the connection's baud rate. Each byte counts as a\
start bit, the data bits, a parity bit unless parity is `N`, and the stop bits: ten bits at 8N1. A write with no pacing\
is not capped. Time spent queued behind other writes is not counted. A write timeout\
partway through returns `write_aborted` with `bytes_written` set to the bytes of completed segments, which is a lower\
bound because the host may have accepted part of the failed segment.

### serial.send_file

Send a prepared file to the device, with the connection's pacing. Use it for long inputs, such as a U-Boot environment\
or a shell script, so the test input lives in a file rather than in tool arguments.

```json
{
  "connection_id": "s1a2b3c4",
  "path": "uboot/env.txt",
  "chunk_size": 16,
  "chunk_delay_ms": 20
}
```

`path` is relative to the files directory, `SERIAL_MCP_FILES_DIR` (default `.serial_mcp/files/`). The server reads only\
regular files strictly inside that directory, so the agent cannot send other files, such as an SSH key, over the serial\
line. It refuses:

- an absolute path, a path that leaves the directory through `..`, a symbolic link that points outside it, and the\
  directory itself;
- a directory, a FIFO, or a device file;
- a file over 1 MiB.

Each refusal returns `invalid_params` before any byte is sent; a missing target is one of them. A file that exists but\
cannot be read returns `file_unreadable`. The server opens the file without following links and checks its type and\
size again on the open handle, so swapping a file for a link or FIFO between the check and the read does not help. A\
hard link or a bind mount that an operator places inside the files directory looks like a regular file there, so do not\
link sensitive files into it.

The pacing arguments override the connection's, as on `serial.write`. Without pacing, the file goes out in 4 KiB\
segments. The estimated duration must fit the `SERIAL_MCP_MAX_WRITE_SECONDS` cap: it is the larger of the pauses\
between segments (the number of segments times the delay) and the time the bytes take on the wire at the connection's\
baud rate, counting each byte's start, data, parity, and stop bits as `serial.write` does. Unlike `serial.write`, the\
wire time counts even without pacing. With the default cap at 115200 baud and 8N1, a file of more than about 690 000\
bytes is refused, although an unpaced `serial.write` of that size is not capped. A transfer that stops early returns\
`write_aborted` with `bytes_written`, as `serial.write` does.

With a port log active, the log records `send_file_start` and `send_file_end` events with that path, and the transfer's\
`tx` entries sit between them, even when the transfer is cancelled.

Returns `{ "ok": true, "bytes_written": 1234, "path": "uboot/env.txt" }`. The path is relative to the files directory,\
so neither the response nor the log shows the operator's directory layout.

### serial.readline

Read a line from the serial port. The read ends when the newline arrives, when `max_bytes` is reached, or when the read\
timeout passes. After a timeout it returns the partial line it has. Uses the connection's newline setting by default.

```json
{
  "connection_id": "s1a2b3c4",
  "timeout_ms": 1000,
  "max_bytes": 4096
}
```

Only `connection_id` is required. `max_bytes` defaults to 4096 and, above 1 MiB, is clamped to 1 MiB with no error.\
Supports `as` and `newline` overrides. The returned data includes the newline when it arrived.

Returns `{ "ok": true, "n_read": 14, "data": "OK 200 ready\r\n", "format": "text", "encoding": "utf-8" }`.

### serial.read_until

Read from the serial port until a delimiter string is received, `max_bytes` is reached, or the read timeout passes.\
After a timeout it returns what it has.

```json
{
  "connection_id": "s1a2b3c4",
  "delimiter": ">",
  "max_bytes": 4096
}
```

Only `connection_id` is required. Default delimiter is `\n`. `max_bytes` defaults to 4096 and is clamped to 1 MiB as on\
`serial.readline`. The returned data includes the delimiter when it arrived.

### serial.flush

Flush serial port buffers (discard pending data).

```json
{
  "connection_id": "s1a2b3c4",
  "what": "both"
}
```

`what` can be `"input"`, `"output"`, or `"both"` (default). Flushing output also cancels writes still queued; they\
return `write_aborted`. Flushing input returns `n_discarded`, the bytes discarded from the server's read buffer; bytes\
the operating system still held are discarded without being counted.

### serial.set_dtr

Set the DTR (Data Terminal Ready) control line. Usage is device-specific.

```json
{
  "connection_id": "s1a2b3c4",
  "value": false
}
```

`value` is required: `true` sets the line high, `false` sets it low. Returns\
`{ "ok": true, "message": "...", "dtr": false }`.

### serial.set_rts

Set the RTS (Request To Send) control line. Usage is device-specific.

```json
{
  "connection_id": "s1a2b3c4",
  "value": true
}
```

`value` is required, as for `serial.set_dtr`. Returns `{ "ok": true, "message": "...", "rts": true }`.

### serial.pulse_dtr

Pulse the DTR line: sets low, waits `duration_ms`, then sets high. Commonly used to reset microcontrollers. A pulse\
that began before a script run claimed the connection still sets the line high when it ends.

```json
{
  "connection_id": "s1a2b3c4",
  "duration_ms": 100
}
```

Only `connection_id` is required. The default duration is 100 ms. A `duration_ms` above 10 000 is clamped to 10 000,\
not rejected, and the result reports the duration used: `{ "ok": true, "message": "...", "duration_ms": 100 }`.

### serial.pulse_rts

Pulse the RTS line: sets low, waits `duration_ms`, then sets high. Some devices use RTS to enter bootloader mode. A\
pulse that began before a script run claimed the connection still sets the line high when it ends.

```json
{
  "connection_id": "s1a2b3c4",
  "duration_ms": 100
}
```

The default duration, the clamp, and the result are the same as for `serial.pulse_dtr`.

---

## Port Log

These tools start, stop, inspect, and annotate the port log of an open connection. `serial.open` can also start a log\
at open time; its section describes the formats, file names, and what each file holds.

### serial.log.start

Start recording the connection's bytes on the wire in new files.

```json
{
  "connection_id": "s1a2b3c4",
  "log_formats": [
    "text",
    "jsonl"
  ],
  "log_text_timestamps": "elapsed"
}
```

Only `connection_id` is required. The formats default to `SERIAL_MCP_LOG_FORMATS`, then `text`. The first `jsonl` event\
is `open`, with the connection's configuration. A connection that is already logging returns `already_logging`; call\
`serial.log.stop` first. If the files cannot be created, the call returns `log_failed`.

Returns:

```json
{
  "ok": true,
  "message": "Logging /dev/ttyUSB0.",
  "connection_id": "s1a2b3c4",
  "log": {
    "formats": [
      "text",
      "jsonl"
    ],
    "files": {
      "text": "<path>",
      "jsonl": "<path>"
    },
    "entries": 0,
    "dropped_bytes": 0
  }
}
```

### serial.log.stop

Flush and close the log files. The connection stays open, and a later `serial.log.start` begins new files.

```json
{
  "connection_id": "s1a2b3c4"
}
```

Returns:

```json
{
  "ok": true,
  "message": "Stopped logging /dev/ttyUSB0.",
  "connection_id": "s1a2b3c4",
  "files": [
    {
      "format": "text",
      "path": "<path>",
      "bytes": 1234
    }
  ],
  "entries": 12,
  "dropped_bytes": 0,
  "dropped_entries": 0,
  "dropped_events": 0,
  "admission_error": null
}
```

A connection that is not logging returns `not_logging`. The drop counters and `admission_error` preserve the\
recording's failure evidence after stop.

### serial.log.status

Report whether the connection is logging.

```json
{
  "connection_id": "s1a2b3c4"
}
```

Returns `{ "ok": true, "logging": false }`, or, while logging, `logging: true` with `formats`, `files`, `entries`,\
`dropped_bytes`, `dropped_entries`, `dropped_events`, and `admission_error`. `entries` counts logged chunks and\
events; the drop counters report payload bytes, complete entries, and observational events not admitted. The limits\
are 8 MiB retained payload, 4,096 ordinary entries, and 1 MiB retained metadata, including the entry being written.\
Each private metadata snapshot is limited to 64 KiB, depth four, and 128 values. A rejected encoding-change event\
sets `admission_error` and stops further admission, so later data is not recorded with stale decoding. Stop and\
restart the log to recover; the serial connection remains open. A non-null admission error or any dropped entries\
means the recording is incomplete.

The metadata size is the serialized ASCII JSON size, including source, event name, and fields. Keys and containers\
count toward the value limit. Depth is measured within each source, name, or fields value, excluding their synthetic\
wrapper. These are admission-retention bounds, not an exact Python heap limit. The `lines` format has separate\
64 KiB limits for unfinished bytes and decoder carry in each direction, described with the log formats above.

### serial.log.mark

Write a labelled marker into the log between the surrounding traffic, for example at the start of a test step.

```json
{
  "connection_id": "s1a2b3c4",
  "label": "step 2: boot"
}
```

The `jsonl` format records `{"event": "mark", "label": "step 2: boot"}` and the `lines` format records the same event.\
The `text` and `raw` files stay byte-identical to the received data. A connection that is not logging returns\
`not_logging`. A rejected marker returns `log_failed`; it is not reported as successfully recorded.

---

## Scripts

These tools run, inspect, and cancel validated scripts. The [script reference](scripts.md) explains directives and\
output matching.

### serial.script.run

Run a script on an open connection. The parser checks the whole script before the runner can send anything.

```json
{
  "connection_id": "s1a2b3c4",
  "path": "boot-smoke.script",
  "vars": {
    "SERVER_IP": "192.0.2.1"
  },
  "log": true,
  "log_formats": [
    "text",
    "jsonl"
  ],
  "wait_ms": 1000
}
```

Pass exactly one of `path` or `source`. Paths must identify regular files strictly inside `SERIAL_MCP_SCRIPTS_DIR`,\
which defaults to `.serial_mcp/scripts/`. A script, whether inline `source` or the file at `path`, is limited to 256\
KiB, and a file must be valid UTF-8. A script over the limit, a missing file, or a path outside the directory returns\
`invalid_params`. `vars` maps variable names to string values. The parser reports every error with its source line. It\
sends no data if parsing fails.

`log` defaults to `true`. If no port log is active, the run starts one using `log_formats`. Without `log_formats`, it\
uses `SERIAL_MCP_LOG_FORMATS`, then `text`. A log that the run starts is closed when the run ends, so the `log_paths`\
in the result name closed files. A log that was already active stays open. Pass `log: false` to avoid starting a new\
log. `wait_ms` accepts an integer or numeric string from 0 to 60000. Its default is 0, which returns immediately.

The response includes `run_id` and `state`. If the run finishes within `wait_ms`, the response includes the full\
result. Each run also writes a result file under `SERIAL_MCP_LOG_DIR`, which the server never deletes. Parse failures\
return `invalid_params` and an `errors` array. Each entry includes the source line, text, and message. A script `path`\
that exists but cannot be read, or an operating-system error while the parser checks the `@send_file` paths, returns\
`file_unreadable`. A `@send_file` file that exists but cannot be read passes that check. The run then ends `errored`\
with the reason `file_error` when the file is missing, is a directory, or is unreadable by permission. Any other read\
error ends it `errored` with the reason `serial_error`. If the port log cannot be started, the call returns\
`log_failed`. If the connection closes while the script is starting, the call returns `not_found`. A pattern search\
longer than the limit (`SERIAL_MCP_SCRIPT_PATTERN_SECONDS`, default 2 s) ends the run `errored` with the reason\
`regex_timeout`; see [Limits](scripts.md#limits).

`script_running` blocks `serial.write`, `serial.send_file`, `serial.configure`, `serial.flush`, `serial.set_dtr`,\
`serial.set_rts`, `serial.pulse_dtr`, and `serial.pulse_rts`. `serial.log.start` and `serial.log.stop` also return\
`script_running` while a run owns the connection. Reads, connection status, log marks, and log status remain available.\
The server rejects another run on the claimed connection. Input from a read/write PTY mirror is not blocked; it still\
reaches the device during the run, between the script's writes.

### serial.script.status

Inspect a run by `run_id`, or inspect the latest run on a `connection_id`. Pass exactly one of them.

```json
{
  "run_id": "<run id>"
}
```

Status includes the state, current source line and text, completed step count, and elapsed seconds. After completion,\
it also includes the full result, failure details, output tail, result path, and port log paths. An unknown `run_id`,\
or a connection with no retained run, returns `not_found`. The server retains 20 finished results.

### serial.script.cancel

Request cancellation of an active run.

```json
{
  "run_id": "<run id>"
}
```

The handler waits up to five seconds for the runner to stop. Three results are possible:

- The runner stopped: `{ "ok": true, "run_id": "...", "state": "...", "result": { ... } }`.
- The runner is still active: `{ "ok": true, "run_id": "...", "state": "...", "cancel_requested": true }`.
- The run had already finished: the same status that `serial.script.status` returns.

Cancelling also removes a write of the run that is still queued behind other writes. An unknown `run_id`, including one\
whose finished run the server no longer retains, returns `not_found`. The connection stays claimed until the runner\
returns.

### serial.script.list

List the regular files directly in `SERIAL_MCP_SCRIPTS_DIR`. The tool skips subdirectories and symbolic links, although\
`serial.script.run` accepts a `path` in a subdirectory. If the directory does not exist, the tool returns an empty list.

Returns\
`{ "ok": true, "scripts": [{ "name": "boot-smoke.script", "size": 412, "description": "Boot check" }], "count": 1 }`.\
`size` is in bytes, and `description` is the first nonempty comment line of the file, or `null` when it has none.

### serial.script.template

Return the directive reference and a script skeleton. The template warns that `@expect` immediately after a command may\
match the device's echo. Anchor the pattern on output the echo cannot contain, or use `@prompt` to consume output\
through a prompt.

---

## Introspection

### serial.connections.list

List all open serial connections with their port, open state, baud rate, encoding, timestamps, and buffered bytes.\
Useful for recovering connection IDs after context loss. `serial.connection_status` returns the full configuration of\
one connection.

```json
{}
```

Returns:

```json
{
  "ok": true,
  "connections": [
    {
      "connection_id": "s1a2b3c4",
      "port": "/dev/ttyUSB0",
      "is_open": true,
      "baudrate": 115200,
      "encoding": "utf-8",
      "opened_at": 1700000000.0,
      "last_seen_ts": 1700000050.0,
      "buffered_bytes": 0,
      "mirror": {
        "pty_path": "/dev/pts/3",
        "link": "/tmp/serial-mcp0",
        "mode": "ro",
        "state": "active",
        "failure_reason": null,
        "pending_bytes": 0,
        "undelivered_bytes": 0
      }
    }
  ],
  "count": 1
}
```

The `mirror` field is only present on connections where `SERIAL_MCP_MIRROR` is `ro` or `rw`. `buffered_bytes` shows how\
many unread bytes are in the connection's read buffer.

---

## Protocol Specs

Tools for managing serial device protocol specs. A spec is a markdown file with YAML front matter. It can be any file\
inside the project directory, which is the parent of the data directory; `serial.spec.template` suggests a path in the\
`specs` directory of the data directory. The spec index, `index.json` in the data directory, records the registered\
specs. When the index exists but cannot be read as a JSON object, every tool that reads it returns `index_corrupt` and\
leaves the file as it is. Delete the file to start a new index, which forgets every registration.

### serial.spec.template

Return a markdown template for a new serial protocol spec. The suggested file name is the device name in lower case,\
with each run of characters other than `a-z` and `0-9` replaced by `-`, and `my-device` when no name is given.

```json
{
  "device_name": "MyDevice"
}
```

Returns:

```json
{
  "ok": true,
  "template": "---\nkind: serial-protocol\n...",
  "suggested_path": "/home/me/project/.serial_mcp/specs/mydevice.md"
}
```

The suggested path is absolute.

### serial.spec.register

Register a spec file in the index. The front matter must have `kind: serial-protocol` and a non-empty `name`. The path\
must be inside the project directory. A relative path resolves against the server's working directory, not the data\
directory. A path outside the project directory and invalid front matter both return `invalid_spec`, and a missing file\
returns `not_found`.

```json
{
  "path": ".serial_mcp/specs/mydevice.md"
}
```

Returns:

```json
{
  "ok": true,
  "spec_id": "a1b2c3d4e5f67890",
  "path": "/home/me/project/.serial_mcp/specs/mydevice.md",
  "name": "MyDevice Protocol",
  "kind": "serial-protocol"
}
```

The `spec_id` is the first 16 hex digits of the SHA-256 of the file's resolved path, so registering the same path again\
updates one entry, and a moved file gets a new id.

### serial.spec.list

List all registered specs with their metadata.

```json
{}
```

Returns `{ "ok": true, "specs": [...], "count": 2 }`. Each entry has `spec_id`, `path`, `name`, and `kind`.

### serial.spec.attach

Attach a registered spec to a connection session (in-memory only). The spec will be available via `serial.spec.get` for\
the duration of the connection. An unknown `spec_id` or a missing file returns `not_found`. Returns\
`{ "ok": true, "spec_id": "...", "path": "..." }`.

```json
{
  "connection_id": "s1a2b3c4",
  "spec_id": "a1b2c3d4e5f67890"
}
```

### serial.spec.get

Get the attached spec for a connection. Returns\
`{ "ok": true, "spec": { "spec_id": "...", "path": "...", "meta": { ... } } }`, or `"spec": null` when none is\
attached.

```json
{
  "connection_id": "s1a2b3c4"
}
```

### serial.spec.read

Read full spec content, file path, and metadata by spec_id. Returns `spec_id`, `path`, `meta` (the front matter),\
`body` (the text after the front matter), and `content` (the whole file). An unknown `spec_id` or a missing file\
returns `not_found`.

```json
{
  "spec_id": "a1b2c3d4e5f67890"
}
```

### serial.spec.search

Search a spec line by line. The query splits on whitespace, and each term matches case-insensitively as a substring. A\
line scores one point for each term it contains. The tool returns the best `k` lines (10 by default), highest score\
first and then in file order, so a broad query can leave later matches out. Each result has the `line` number, its\
`text`, its `score`, and a `context` of the line before and the line after.

```json
{
  "spec_id": "a1b2c3d4e5f67890",
  "query": "baud rate",
  "k": 10
}
```

Returns:

```json
{
  "ok": true,
  "results": [
    {
      "line": 12,
      "text": "...",
      "score": 2,
      "context": "11: ...\n12: ...\n13: ..."
    }
  ],
  "count": 1
}
```

---

## Tracing

Tools for inspecting the JSONL trace log. Tracing is enabled by default and records every tool call. Unless\
`SERIAL_MCP_TRACE_PAYLOADS` is set, the trace strips the top-level arguments named `data`, `source`, and `vars` from\
the traced arguments of every tool, plugin tools included.

Each tool call records two events: `tool_call_start`, and `tool_call_end` with the outcome. A call to an unknown tool\
records both too, with `error_code` set to `unknown_tool`. The `connection_id` field is the call's `connection_id`\
argument, or `null` when the call has none. `ts` is a UTC timestamp with a `+00:00` offset, and `duration_ms` is in\
milliseconds, rounded to 0.1:

```jsonl
{"ts":"2025-01-01T00:00:00.000000+00:00","event":"tool_call_start","tool":"serial.read","args":{"connection_id":"s1"},"connection_id":"s1"}
{"ts":"2025-01-01T00:00:00.050000+00:00","event":"tool_call_end","tool":"serial.read","ok":true,"error_code":null,"duration_ms":50.0,"connection_id":"s1"}
```

The server writes each event to `traces/trace.jsonl` in the data directory and keeps the newest 2000 events in memory.\
The trace file receives every event, and the tools below read the memory ring.

### serial.trace.status

Return tracing config and event count.

```json
{}
```

Returns:

```json
{
  "ok": true,
  "enabled": true,
  "event_count": 42,
  "file_path": "/home/me/project/.serial_mcp/traces/trace.jsonl",
  "file_state": "active",
  "file_error": null,
  "payloads_logged": false,
  "max_payload_bytes": 16384
}
```

`file_state` is `disabled`, `active`, `failed`, or `closed`; in-memory tracing remains available when the file sink\
fails. `file_error` reports a sanitized exception class and errno, without file contents or exception text. A runtime\
write, flush, or cleanup failure disables the sink and emits one warning without changing tool results. Restart the\
server to retry a failed sink. A trace file that cannot open when the server starts is a failed sink too, and the\
server starts with tracing in memory only. When tracing\
is off, `serial.trace.status` returns only `enabled` (`false`), `file_state` (`disabled`), and `file_error` (`null`).

### serial.trace.tail

Return the last N trace events (default 50) from the memory ring, which holds at most 2000. Zero returns no events;\
negative or invalid counts return `invalid_params`, even when tracing is disabled. Positive integer strings are\
accepted. When tracing is off, the result is `{ "ok": true, "enabled": false }`.

```json
{
  "n": 20
}
```

Returns `{ "ok": true, "events": [{ "ts": "...", "event": "tool_call_start", "tool": "serial.read", ... }, ...] }`.

---

## Plugins

Tools for managing user plugins. Plugins live in the `plugins` directory of the data directory and add device-specific\
tools without modifying the core server; they load only when `SERIAL_MCP_PLUGINS` enables them.\
[Plugins](../how-to/use-plugins.md) explains enabling, installing, and writing them, and the [plugin interface\
reference](plugin-api.md) states the module contract and the load rules.

### serial.plugin.template

Return a Python plugin template. Optionally pre-fill with a device name. The suggested file name is the device name in\
lower case, with each run of characters other than `a-z` and `0-9` replaced by `_`, and `my_device` when no name is\
given.

```json
{
  "device_name": "MyDevice"
}
```

Returns:

```json
{
  "ok": true,
  "template": "\"\"\"Plugin for MyDevice...",
  "suggested_path": "/home/me/project/.serial_mcp/plugins/mydevice.py"
}
```

The suggested path is absolute.

### serial.plugin.list

List loaded plugins with their tool names and metadata.

```json
{}
```

Returns:

```json
{
  "ok": true,
  "plugins": [
    {
      "name": "gps",
      "path": "/path/to/.serial_mcp/plugins/gps.py",
      "tools": [
        "gps.get_position"
      ],
      "meta": {
        "description": "NMEA GPS module plugin",
        "device_name_contains": "GPS"
      }
    }
  ],
  "count": 1,
  "plugins_dir": "/path/to/.serial_mcp/plugins",
  "enabled": true,
  "policy": "*"
}
```

The `meta` field is plugin-defined (optional). Common keys: `description`, `device_name_contains`. `policy` is\
`disabled`, `*` when every plugin may load, or the allowed plugin names as a sorted, comma-separated list.

### serial.plugin.reload

Hot-reload a plugin by name. Re-imports the module and refreshes tools. If the reload fails, the plugin stays unloaded\
and its tools are gone until a later `serial.plugin.load` succeeds. When `SERIAL_MCP_PLUGINS` disables plugins or does\
not allow the name, the call returns `plugins_disabled`. Otherwise an unknown or unloaded name returns `not_found`, and\
a failed import or validation returns `plugin_error`. The [interface\
reference](plugin-api.md#reload-and-failed-loads) describes what a failure leaves behind.

```json
{
  "name": "gps"
}
```

Returns `{ "ok": true, "name": "gps", "tools": ["gps.get_position"], "notified": true }`. `notified` tells whether the\
server managed to tell the client that its tool list changed.

### serial.plugin.load

Load a new plugin from a file or directory path. The path must be inside the plugins directory. A relative path is\
looked up in the plugins directory first, then in the project root, the directory that holds `.serial_mcp/`, then in\
the server's working directory; the first match wins. So `gps.py` and the example below both work wherever the server\
runs. Loading a plugin that is already loaded replaces it.

```json
{
  "path": ".serial_mcp/plugins/gps.py"
}
```

The server checks the plugin policy before it runs any plugin code. A policy that excludes the plugin returns\
`plugins_disabled`. A path outside the plugins directory, an invalid plugin, and a tool name that collides with an\
existing tool return `plugin_error`. An empty `path` returns `invalid_params`.

Returns:

```json
{
  "ok": true,
  "name": "gps",
  "tools": [
    "gps.get_position"
  ],
  "notified": true,
  "hint": "Plugin loaded on the server. The client may need a restart to call the new tools."
}
```

---

## Errors

A failed call returns `{ "ok": false, "error": { "code": "...", "message": "..." } }`. Match on `code`; the `message`\
is written for people and can change. Some errors add fields, such as `bytes_written` on `write_aborted` and `errors`\
on a script parse failure.

### Errors any tool can return

The server maps an exception that a tool raises to one of these codes. The same mapping applies to plugin tools.

| Code | Returned when | What to do |
| -- | -- | -- |
| `unknown_tool` | The name matches no registered tool. A plugin tool that is not loaded counts, and so does a dotted name when `SERIAL_MCP_TOOL_SEPARATOR` renamed the tools. | Use a name from the client's tool list. |
| `not_found` | A lookup fails: an unknown `connection_id`, `spec_id`, or `run_id`, a spec file that no longer exists, a plugin that is not loaded, or a connection that closed while a log or script was starting. | Call `serial.connections.list` for connection IDs, or the matching list tool. |
| `invalid_params` | An argument is the wrong type, is out of range, or conflicts with another argument. This includes a script that fails to parse, which adds an `errors` array. | Read the message, and correct the argument. |
| `limit_reached` | `serial.open` when the server already holds `SERIAL_MCP_MAX_CONNECTIONS` connections. | Close a connection, or raise the variable. |
| `io_error` | The serial layer failed: the port cannot be opened (it does not exist, you lack permission, or another process holds its lock), or an I/O call on an open port failed. | Check the port with `serial.list_ports`, and reopen it. |
| `disconnected` | A call raised `ConnectionError`. | Check `serial.connection_status`, and reopen the connection if it is gone. |
| `timeout` | A call raised `TimeoutError`. The message is `Serial operation timed out.` A read that finds no data does not return this: it returns an empty result. | Retry, or check the device. |
| `internal` | Any other exception. The message names the tool and says to check the server log, which goes to stderr. | Report it, with the server log. |

### Errors that belong to specific tools

| Code | Returned when | What to do |
| -- | -- | -- |
| `already_open` | `serial.open` for a port that this server already holds open. The message names the connection. | Use that connection, or close it first. |
| `script_running` | A script run owns the connection. [Scripts](#scripts) lists the tools it blocks. | Wait for the run, or call `serial.script.cancel`. |
| `connection_closed` | `serial.write` or `serial.send_file` queued a write, and the connection closed before the write started. | Reopen the connection. |
| `write_aborted` | `serial.write` or `serial.send_file` stopped early, because `serial.flush` discarded the write, the connection closed mid-write, or a write timed out. The result carries `bytes_written`. | Read `bytes_written` to see how much went out, then resend the rest. |
| `invalid_value` | `serial.write` got `data` that is not valid hex or base64 for its `as` setting. | Correct the data or the `as` value. |
| `file_unreadable` | A file exists but cannot be read: the target of `serial.send_file`, the `path` of `serial.script.run` or a `@send_file` path that the parser checks, or the directory that `serial.script.list` lists. | Fix the permissions on the file or directory. |
| `log_failed` | The port log could not start in `serial.open`, `serial.log.start`, or `serial.script.run`, or `serial.log.mark` could not record its marker. A failed `serial.open` also closes the port. | Check the log directory, and the marker's size. |
| `already_logging` | `serial.log.start` on a connection that is already logging. | Call `serial.log.stop` first. |
| `not_logging` | `serial.log.stop` or `serial.log.mark` on a connection that is not logging. | Call `serial.log.start`. |
| `invalid_spec` | `serial.spec.register` for a path outside the project directory, or for a file whose front matter lacks `kind: serial-protocol` or a `name`. | Move the file, or correct the front matter. |
| `index_corrupt` | A spec tool found that the spec index exists but is not a readable JSON object. | Fix the file, or delete it to start a new index. |
| `plugins_disabled` | `serial.plugin.load` or `serial.plugin.reload` for a plugin that `SERIAL_MCP_PLUGINS` does not allow, or while plugins are disabled. | Set `SERIAL_MCP_PLUGINS`, and restart the server. |
| `plugin_error` | A plugin load or reload failed: the path is outside the plugins directory, the module is invalid, importing it raised, its name is reserved, or a tool name collides. | Fix the plugin, and call `serial.plugin.load`. |
