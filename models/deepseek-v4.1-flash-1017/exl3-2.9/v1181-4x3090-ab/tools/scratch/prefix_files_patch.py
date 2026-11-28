#!/usr/bin/env python
"""prefix_files_patch.py — the kept shared starts (harness prefixes) on disk, loaded at boot, for ~/maya-ds4-v1181
(branch perf/prefix-files).  Each replacement must match exactly once; any failure aborts before writing."""
import sys

P = '/home/aisever/maya-ds4-v1181/src/ds4/ds4_main.cpp'


def rep(s, old, new):
    n = s.count(old)
    if n != 1:
        print(f'FAIL: {n} matches for: {old[:100]!r}')
        sys.exit(1)
    return s.replace(old, new)


s = open(P, encoding='utf-8').read()

s = rep(s,
    '    const size_t prefix_min = (size_t) std::max(1.0, env_num("MAYA_DS4_PREFIX_MIN", 1024));\n',
    '    const size_t prefix_min = (size_t) std::max(1.0, env_num("MAYA_DS4_PREFIX_MIN", 1024));\n'
    '    // (prefix_files) the kept starts on disk too - MAYA_DS4_PREFIX_DIR, or <pack>/prefixes; empty: none - in the\n'
    '    // slots\' .bin/.meta form (the bytes slot_save gives and slot_load takes), so a restart begins with them\n'
    '    std::filesystem::path prefix_dir = std::getenv("MAYA_DS4_PREFIX_DIR")\n'
    '                                           ? std::filesystem::path(std::getenv("MAYA_DS4_PREFIX_DIR"))\n'
    '                                           : std::filesystem::path(pack) / "prefixes";\n'
    '    if (prefix_max > 0) {\n'
    '        std::error_code ec;\n'
    '        std::filesystem::create_directories(prefix_dir, ec);\n'
    '        if (!std::filesystem::is_directory(prefix_dir, ec)) prefix_dir.clear();\n'
    '    } else prefix_dir.clear();\n'
    '    // a start\'s files are named by its tokens\' hash (a start kept again lands in the same files)\n'
    '    const auto prefix_name = [&](const std::vector<int32_t>& t) {\n'
    '        uint64_t h = 1469598103934665603ull;\n'
    '        for (int32_t x : t) {\n'
    '            h ^= (uint64_t) (uint32_t) x;\n'
    '            h *= 1099511628211ull;\n'
    '        }\n'
    '        char buf[48];\n'
    '        std::snprintf(buf, sizeof buf, "prefix-%016llx", (unsigned long long) h);\n'
    '        return prefix_dir / (std::string(buf) + ".bin");\n'
    '    };\n'
    '    // the start on disk (false: not written)\n'
    '    const auto prefix_write = [&](const Prefix& p) -> bool {\n'
    '        if (prefix_dir.empty() || p.data.empty()) return false;\n'
    '        const std::string path = prefix_name(p.tokens).string();\n'
    '        std::error_code ec;\n'
    '        {\n'
    '            std::ofstream f(path + ".tmp", std::ios::binary | std::ios::trunc);\n'
    '            f.write((const char*) p.data.data(), (std::streamsize) p.data.size());\n'
    '            f.flush();\n'
    '            if (!f) {\n'
    '                std::filesystem::remove(path + ".tmp", ec);\n'
    '                return false;\n'
    '            }\n'
    '        }\n'
    '        std::filesystem::rename(path + ".tmp", path, ec);\n'
    '        return !ec && meta_write(meta_of(path), p.tokens, p.data.size(), {}, {});\n'
    '    };\n'
    '    // its files gone (a start that gave way, or did not load)\n'
    '    const auto prefix_unlink = [&](const Prefix& p) {\n'
    '        if (prefix_dir.empty()) return;\n'
    '        std::error_code ec;\n'
    '        const std::string path = prefix_name(p.tokens).string();\n'
    '        std::filesystem::remove(path, ec);\n'
    '        std::filesystem::remove(meta_of(path), ec);\n'
    '    };\n')

s = rep(s,
    '            total -= prefixes[lru].data.size();\n'
    '            prefixes.erase(prefixes.begin() + (long) lru);\n',
    '            total -= prefixes[lru].data.size();\n'
    '            prefix_unlink(prefixes[lru]);   // (its files go with it)\n'
    '            prefixes.erase(prefixes.begin() + (long) lru);\n')

s = rep(s,
    '                     prefixes.size(), gb(total).c_str());\n'
    '    };\n'
    '    // kept start i back in the model',
    '                     prefixes.size(), gb(total).c_str());\n'
    '        if (!prefix_dir.empty() && !prefix_write(prefixes.back()))\n'
    '            std::fprintf(stderr, "ds4: the shared start is not on disk (folder %s)\\n", prefix_dir.string().c_str());\n'
    '    };\n'
    '    // kept start i back in the model')

s = rep(s,
    '            prefixes.erase(prefixes.begin() + i);\n'
    '            m.reset();\n'
    '            return false;\n',
    '            prefix_unlink(p);\n'
    '            prefixes.erase(prefixes.begin() + i);\n'
    '            m.reset();\n'
    '            return false;\n')

s = rep(s,
    '    if (slot_max > 0 && slot_ram_budget > 0) {\n'
    '        char msg[256];\n',
    '    // (prefix_files) a previous run\'s kept starts: the newest prefix_max of them within the budget, as they were kept\n'
    '    if (!prefix_dir.empty()) {\n'
    '        struct PFound {\n'
    '            std::string bin;\n'
    '            std::vector<int32_t> toks;\n'
    '            uint64_t bytes;\n'
    '            fs::file_time_type t;\n'
    '        };\n'
    '        std::vector<PFound> found;\n'
    '        std::error_code ec;\n'
    '        for (const auto& de : std::filesystem::directory_iterator(prefix_dir, ec)) {\n'
    '            const std::string fn = de.path().filename().string(), p = de.path().string();\n'
    '            if (fn.rfind("prefix-", 0) != 0) continue;\n'
    '            if (fn.size() > 5 && fn.compare(fn.size() - 5, 5, ".meta") == 0) {\n'
    '                const std::string bin = p.substr(0, p.size() - 5) + ".bin";\n'
    '                PFound fd{bin, {}, 0, fs::last_write_time(de.path(), ec)};\n'
    '                std::vector<int64_t> cks;\n'
    '                std::vector<Pic> pics;\n'
    '                const uint64_t have = fs::exists(bin, ec) ? (uint64_t) fs::file_size(bin, ec) : 0;\n'
    '                if (meta_read(p, fd.toks, fd.bytes, cks, pics) && have == fd.bytes && fd.bytes > 0 &&\n'
    '                    fd.toks.size() >= prefix_min)\n'
    '                    found.push_back(std::move(fd));\n'
    '                else {\n'
    '                    std::filesystem::remove(p, ec);\n'
    '                    std::filesystem::remove(bin, ec);\n'
    '                }\n'
    '            } else if (fn.size() > 4 && fn.compare(fn.size() - 4, 4, ".bin") == 0) {\n'
    '                if (!fs::exists(meta_of(p), ec)) std::filesystem::remove(p, ec);\n'
    '            } else std::filesystem::remove(p, ec);   // (a .tmp an interrupted write left)\n'
    '        }\n'
    '        std::sort(found.begin(), found.end(), [](const PFound& a, const PFound& b) { return a.t > b.t; });\n'
    '        uint64_t total = 0;\n'
    '        size_t loaded = 0;\n'
    '        for (auto& fd : found) {\n'
    '            if ((int) loaded >= prefix_max || total + fd.bytes > prefix_budget) {\n'
    '                std::filesystem::remove(fd.bin, ec);\n'
    '                std::filesystem::remove(meta_of(fd.bin), ec);\n'
    '                continue;\n'
    '            }\n'
    '            std::ifstream f(fd.bin, std::ios::binary);\n'
    '            Prefix p;\n'
    '            p.data.resize((size_t) fd.bytes);\n'
    '            if (!f.read((char*) p.data.data(), (std::streamsize) fd.bytes)) {\n'
    '                std::filesystem::remove(fd.bin, ec);\n'
    '                std::filesystem::remove(meta_of(fd.bin), ec);\n'
    '                continue;\n'
    '            }\n'
    '            p.tokens = std::move(fd.toks);\n'
    '            p.used = ++prefix_clock;\n'
    '            total += fd.bytes;\n'
    '            ++loaded;\n'
    '            prefixes.push_back(std::move(p));\n'
    '        }\n'
    '        if (loaded) {\n'
    '            char msg[320];\n'
    '            std::snprintf(msg, sizeof msg,\n'
    '                         "%zu shared start(s) kept from earlier runs (%s): a new conversation behind one of them reads "\n'
    '                         "only its own part",\n'
    '                         loaded, gb(total).c_str());\n'
    '            note(msg);\n'
    '        }\n'
    '    }\n'
    '    if (slot_max > 0 && slot_ram_budget > 0) {\n'
    '        char msg[256];\n')

open(P, 'w', encoding='utf-8').write(s)
print('prefix_files: all edits applied')
