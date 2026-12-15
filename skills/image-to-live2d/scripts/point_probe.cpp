// Read the evaluated mesh after setting one hand on the rest pose.
// Built only with the user's Cubism Native SDK Core.
#include <Live2DCubismCore.h>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>

using Error = std::runtime_error;
#ifdef _WIN32
#include <malloc.h>
using Buffer = std::unique_ptr<void, decltype(&_aligned_free)>;
#else
using Buffer = std::unique_ptr<void, decltype(&std::free)>;
#endif

static Buffer allocate(unsigned size, unsigned alignment) {
#ifdef _WIN32
    auto* p = size ? _aligned_malloc(size, alignment) : nullptr;
    if (!p) throw Error("allocation failed");
    return Buffer(p, &_aligned_free);
#else
    void* p = nullptr;
    if (!size || posix_memalign(&p, alignment, size)) throw Error("allocation failed");
    return Buffer(p, &std::free);
#endif
}

static std::string line() {
    std::string text;
    if (!std::getline(std::cin, text) || text.empty()) throw Error("missing input");
    return text;
}

static int lookup(const std::map<std::string, int>& ids) {
    const auto id = line();
    auto p = ids.find(id);
    if (p == ids.end()) throw Error("unknown ID " + id);
    return p->second;
}

static void check(const char* path) {
    std::ifstream input(path, std::ios::ate | std::ios::binary);
    if (!input || input.tellg() < 64 || input.tellg() > 0x7fffffff) throw Error("invalid moc3 size");
    const auto size = static_cast<unsigned>(input.tellg());
    auto data = allocate(size, csmAlignofMoc);
    input.seekg(0);
    if (!input.read(static_cast<char*>(data.get()), size) || !csmHasMocConsistency(data.get(), size))
        throw Error("invalid moc3");
    auto* moc = csmReviveMocInPlace(data.get(), size);
    if (!moc) throw Error("Core cannot load moc3");
    const auto bytes = csmGetSizeofModel(moc);
    auto memory = allocate(bytes, csmAlignofModel);
    auto* m = csmInitializeModelInPlace(moc, memory.get(), bytes);
    if (!m) throw Error("model init failed");

    csmVector2 canvas, origin;
    float ppu;
    csmReadCanvasInfo(m, &canvas, &origin, &ppu);
    if (!(canvas.X > 0 && canvas.Y > 0 && ppu > 0) || !std::isfinite(canvas.X+canvas.Y+ppu))
        throw Error("invalid canvas");
    std::cout << std::setprecision(16) << "CANVAS\t" << canvas.X << '\t' << canvas.Y << '\n';
    std::map<std::string, int> params, meshes;
    const int num = csmGetParameterCount(m);
    const auto lo = csmGetParameterMinimumValues(m), hi = csmGetParameterMaximumValues(m);
    for (int i = 0; i < num; i++) {
        const char* name = csmGetParameterIds(m)[i];
        if (!params.emplace(name, i).second) throw Error("duplicate parameter ID");
        std::cout << "PARAM\t" << name << '\t' << lo[i] << '\t' << hi[i] << '\n';
    }
    const auto counts = csmGetDrawableVertexCounts(m);
    for (int i = 0; i < csmGetDrawableCount(m); i++) {
        const char* name = csmGetDrawableIds(m)[i];
        if (!meshes.emplace(name, i).second) throw Error("duplicate mesh ID");
        std::cout << "MESH\t" << name << '\t' << counts[i] << '\n';
    }
    auto* values = csmGetParameterValues(m);
    const int arms = std::stoi(line());
    for (int arm = 0; arm < arms; arm++) {
        const int index = lookup(meshes);
        std::copy_n(csmGetParameterDefaultValues(m), num, values);
        const int keys = std::stoi(line());
        for (int j = 0; j < keys; j++) {
            const int k = lookup(params);
            const float val = std::stof(line());
            if (!std::isfinite(val) || val < lo[k] || val > hi[k]) throw Error("Hand outside range");
            values[k] = val;
        }
        csmUpdateModel(m);
        const auto verts = csmGetDrawableVertexPositions(m)[index];
        const auto uv = csmGetDrawableVertexUvs(m)[index];
        const auto alpha = csmGetDrawableOpacities(m)[index];
        if (!verts || !uv || counts[index] <= 0) throw Error("empty finger mesh");
        std::cout << "ARM\t" << csmGetDrawableTextureIndices(m)[index] << '\t' << alpha << '\n';
        for (int i = 0; i < counts[index]; i++) {
            const double x = origin.X + double(verts[i].X) * ppu;
            const double y = origin.Y - double(verts[i].Y) * ppu;
            if (!std::isfinite(x + y + uv[i].X + uv[i].Y)) throw Error("nonfinite vertex");
            std::cout << "V\t" << x << '\t' << y << '\t' << uv[i].X << '\t' << uv[i].Y << '\n';
        }
    }
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    try {
        check(argv[1]);
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
