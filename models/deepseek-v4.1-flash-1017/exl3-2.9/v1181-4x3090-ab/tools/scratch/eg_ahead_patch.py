#!/usr/bin/env python
"""eg_ahead_patch.py — apply the Engram issue-ahead (token 0) change to ~/maya-ds4-v1181 (branch perf/eg-ahead).
Each replacement must match exactly once; any failure aborts before writing."""
import sys

ROOT = '/home/aisever/maya-ds4-v1181/src/ds4/'


def rep(path, pairs):
    p = ROOT + path
    s = open(p, encoding='utf-8').read()
    for old, new in pairs:
        n = s.count(old)
        if n != 1:
            print(f'FAIL {path}: {n} matches for: {old[:90]!r}')
            sys.exit(1)
        s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print(f'ok {path}: {len(pairs)} edits')


rep('ds4_model.cu', [
    ("    std::vector<std::unique_ptr<EgBatch>> eg_win;\n",
     "    std::vector<std::unique_ptr<EgBatch>> eg_win;\n"
     "    // (eg_ahead1, MAYA_DS4_EG_AHEAD) the next window's first token's rows, asked for when the previous window's\n"
     "    // verdict names it: every Engram layer's into a scratch of their own, then into the row cache (eg_ahead1_end,\n"
     "    // before the window asks), so the window's eg_issue finds them as copies.  The reads start a draft loop\n"
     "    // earlier; one not done by then is read again by the window, as without this.\n"
     "    struct EgAhead1 {\n"
     "        std::vector<uint8_t> rows;\n"
     "        std::vector<std::unique_ptr<EgBatch>> b;\n"
     "    };\n"
     "    std::unique_ptr<EgAhead1> eg_a1;\n"),
    ("        eg_pre.reset();\n    }\n",
     "        eg_pre.reset();\n    }\n"
     "    // (eg_ahead1) the token `token` at position p (the next window's first; the state's tokens before it are its\n"
     "    // look-back): its rows of every Engram layer read now into eg_a1's scratch, collected before the window asks\n"
     "    void eg_ahead_token(int64_t p, int token) {\n"
     "        static const bool on = [] {\n"
     "            const char* v = std::getenv(\"MAYA_DS4_EG_AHEAD\");\n"
     "            return v != nullptr && std::atoi(v) != 0;\n"
     "        }();\n"
     "        if (!on || pk.eg_layers <= 0 || eg_cache.capacity() == 0 || token < 0 || token >= g.vocab ||\n"
     "            p < 0 || p > (int64_t) ctoks.size())\n"
     "            return;\n"
     "        eg_ahead1_end();\n"
     "        const int nl = pk.eg_layers, cols = (pk.eg_ngram - 1) * pk.eg_heads;\n"
     "        const size_t per = (size_t) cols * (pk.eg_hd + pk.eg_hd / 32);\n"
     "        auto a = std::make_unique<EgAhead1>();\n"
     "        a->rows.assign((size_t) nl * per, 0);\n"
     "        const int64_t c0 = std::max<int64_t>(0, p - (pk.eg_ngram - 1));\n"
     "        std::vector<int32_t> cts((size_t) (p + 1 - c0));\n"
     "        for (int64_t q = c0; q <= p; ++q) cts[(size_t) (q - c0)] = q < p ? ctoks[(size_t) q] : ctok(p, token);\n"
     "        size_t nb = 0;\n"
     "        for (int li = 0; li < nl; ++li) {\n"
     "            if (li < (int) g.eg_layers.size() && away(g.eg_layers[(size_t) li])) continue;   // (the pool: not here)\n"
     "            a->b.emplace_back(new EgBatch());\n"
     "            eg_issue(p, 1, li, a->rows.data() + nb * per, *a->b.back(), false, false, false, nullptr, cts.data(), c0);\n"
     "            eg_io.submit(*a->b.back());\n"
     "            ++nb;\n"
     "        }\n"
     "        if (nb > 0) eg_a1 = std::move(a);\n"
     "    }\n"
     "    // (eg_ahead1) the rows asked for above, waited for and into the row cache (a window's own eg_issue comes after)\n"
     "    void eg_ahead1_end() {\n"
     "        if (!eg_a1) return;\n"
     "        for (auto& b : eg_a1->b) eg_finish(*b, false);\n"
     "        eg_a1.reset();\n"
     "    }\n"),
    ("        const int64_t eg_w0 = eg_wait_ns.load();\n"
     "        for (int li = 0; li < pk.eg_layers; ++li) {\n"
     "            EgBatch& b = *eg_win[(size_t) li];\n"
     "            if (b.live) eg_finish(b);   // (a window that failed midway: its reads end before h_eg is reused)\n",
     "        const int64_t eg_w0 = eg_wait_ns.load();\n"
     "        eg_ahead1_end();   // (eg_ahead1: the first token's rows, asked for a round ago, into the cache before the window asks)\n"
     "        for (int li = 0; li < pk.eg_layers; ++li) {\n"
     "            EgBatch& b = *eg_win[(size_t) li];\n"
     "            if (b.live) eg_finish(b);   // (a window that failed midway: its reads end before h_eg is reused)\n"),
    ("int Model::verify_max() const { return kWin; }\n",
     "int Model::verify_max() const { return kWin; }\n"
     "// (eg_ahead1, MAYA_DS4_EG_AHEAD) the next window's first token at pos(): its Engram rows read ahead of the window\n"
     "void Model::eg_ahead(int token) {\n"
     "    Impl& p = *p_;\n"
     "    if (p.part_link()) return;   // (a part's windows come with their rows through the link)\n"
     "    p.eg_ahead_token(p.pos, token);\n"
     "}\n"),
])

rep('ds4_model.hpp', [
    ("    int verify_max() const;\n",
     "    int verify_max() const;\n"
     "    /// (MAYA_DS4_EG_AHEAD) the next window's first token (at pos()): its Engram rows read ahead of the window,\n"
     "    /// into the row cache - the same bytes reach the model either way\n"
     "    void eg_ahead(int token);\n"),
])

rep('ds4_main.cpp', [
    ("            if (!m.verify(tok, lw, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n",
     "            if (!m.verify(tok, lw, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n"
     "            m.eg_ahead(next);   // (eg_ahead1: the next round's first token, its rows read while the lookup runs)\n"),
    ("            if (!m.verify(tok, drafts, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n"
     "            if (rl.on()) rl.note(pos0, from_lk,",
     "            if (!m.verify(tok, drafts, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n"
     "            m.eg_ahead(next);   // (eg_ahead1: the next round's first token, its rows read during the draft loop)\n"
     "            if (rl.on()) rl.note(pos0, from_lk,"),
    ("            if (!m.verify(tok, drafts, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n"
     "            if (rl.on()) rl.note(pos0, true,",
     "            if (!m.verify(tok, drafts, temperature, top_p, top_k, min_p, seed, counter, acc, next, err)) return false;\n"
     "            m.eg_ahead(next);   // (eg_ahead1)\n"
     "            if (rl.on()) rl.note(pos0, true,"),
])
print('all edits applied')
