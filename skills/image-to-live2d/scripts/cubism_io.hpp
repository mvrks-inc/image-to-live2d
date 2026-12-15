#pragma once
#include <algorithm>
#include <cmath>
#include <cstdlib>
#ifdef _WIN32
#include <malloc.h>
#endif
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include "CubismFramework.hpp"
#include "CubismModelSettingJson.hpp"
#include "ICubismAllocator.hpp"
#include "Id/CubismId.hpp"
#include "Model/CubismMoc.hpp"
#include "Model/CubismModel.hpp"
#include "Motion/CubismExpressionMotion.hpp"
#include "Motion/CubismMotion.hpp"
#include "Motion/CubismMotionManager.hpp"
#include "Utils/CubismJson.hpp"

using namespace Csm;
namespace fs = std::filesystem;
using Error = std::runtime_error;

struct Heap final : ICubismAllocator {
    void* Allocate(csmSizeType size) override { return std::malloc(size); }
    void Deallocate(void* p) override { std::free(p); }
    void* AllocateAligned(csmSizeType size, csmUint32 align) override {
#ifdef _WIN32
        return _aligned_malloc(size, std::max<size_t>(align, sizeof(void*)));
#else
        void* p = nullptr;
        return posix_memalign(&p, std::max<size_t>(align, sizeof(void*)), size) ? nullptr : p;
#endif
    }
    void DeallocateAligned(void* p) override {
#ifdef _WIN32
        _aligned_free(p);
#else
        std::free(p);
#endif
    }
};

static std::vector<csmByte> readAsset(const fs::path& root, const fs::path& file) {
    auto path = fs::canonical(root / file);
    auto rel = path.lexically_relative(root);
    if (file.is_absolute() || rel.empty() || *rel.begin() == ".." || !fs::is_regular_file(path))
        throw Error("outside model or invalid file");
    const auto size = fs::file_size(path);
    if (size == 0 || size > 0x7fffffff) throw Error("empty or oversized asset");
    std::vector<csmByte> data(size);
    std::ifstream in(path, std::ios::binary);
    if (!in.read(reinterpret_cast<char*>(data.data()), size)) throw Error("read failed");
    return data;
}

// CubismExpressionMotion::Create can return an empty object on JSON parse failure.
static void checkJson(const std::vector<csmByte>& data) {
    auto* json = Utils::CubismJson::Create(data.data(), data.size());
    if (!json) throw Error("Cubism JSON parse failed");
    Utils::CubismJson::Delete(json);
}

