# Design notes and sources

What was read before building Play2TV, and what it changed.

| Source | What it says | What Play2TV does |
|---|---|---|
| Tian et al., [*Cast Away: On the Security of DLNA Deployments in the SmartTV Ecosystem*](https://diaowenrui.github.io/paper/qrs22-tian.pdf) | 62.4% of the casting apps studied had at least one security issue. It recommends file URLs that cannot be guessed, refusing any request that is not the cast file, and distrusting "TVs" that are really on the local machine. | Random URL for every launch; requests from any other IP or path get a 404; renderers on this computer are labelled "(this PC)". |
| Naseri Majd and Farhadi, [*IAR: An Interaction-Aware Approach to Post-Seek Recovery in Adaptive HLS Streaming*](https://arxiv.org/pdf/2610.33120) | After seeking outside the buffer, a conservative first request cut resume delay by a median of 2 s compared with standard hls.js. | The maximum quality can be lowered while playing. It is a manual choice, not the paper's algorithm. |
| Ghasemi et al., [*Performance Characterization of a Commercial Video Streaming Service*](https://www.cs.princeton.edu/~jrex/papers/imc16.pdf) | Re-buffering and startup latency are still common, with causes on the server, the network and the client. | Streams are checked before being sent, and errors say which side failed: the stream, the TV or the firewall. |
| LG, [AV formats on webOS TV 6.0](https://webostv.developer.lge.com/develop/specifications/video-audio-60) | MPEG-TS supports H.264, HEVC and MPEG-2 video with AAC, MP3, AC-3 and E-AC-3 audio, among others. Opus is not listed. | Those codecs are copied untouched into MPEG-TS; the rest is converted to H.264 and AAC. |
| [UPnP AVTransport](https://openconnectivity.org/wp-content/uploads/2015/11/UPnP-av-AVTransport-v3-Service.pdf) | The actions used to control a renderer. | A live-converted stream cannot be seeked by the TV, so seeking relaunches it at the new point. |

Existing tools: [Go2TV](https://github.com/alexballas/go2tv) (DLNA and Chromecast, many more features) and [Lanterna](https://github.com/daniel-g-carrasco/lanterna) (Chromecast, GTK 4). If you need Chromecast today, use one of them. No code was taken from either.
