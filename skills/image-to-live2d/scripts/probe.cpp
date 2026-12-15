// Headless, one-shot test. Build with run_probe.py and the user's Cubism Native SDK.
#include "cubism_io.hpp"

// Keep only the first visible pose and (for --events) one previous sample.
using Vertex = Live2D::Cubism::Core::csmVector2;
struct Delta {
    struct Change { int frame, before, after; };
    std::vector<Vertex> previous;
    std::vector<signed char> winding;
    std::vector<Change> visibility, orders;
    int nVisibility = 0, nOrders = 0, oldOrder = 0;
    bool wasVisible = false;
    double lastAlpha = 0, maxStep2 = 0, alphaFrom = 0, alphaTo = 0;
    int moveAt = 0, fadeAt = 0, reversedAt = 0, reversed = 0;
    int texture = -1;
    double left = 0, top = 0, right = 0, bottom = 0;

    void scan(const CubismModel& m, int i, int frame, bool visible, double alpha,
              const Vertex* vertices, int count, int order) {
        if (frame && (visible || wasVisible)) {
            if (wasVisible != visible && ++nVisibility <= 4)
                visibility.push_back({frame, wasVisible, visible});
            if (order != oldOrder && ++nOrders <= 4) orders.push_back({frame, oldOrder, order});
            if (std::abs(alpha - lastAlpha) > std::abs(alphaTo - alphaFrom)) {
                alphaFrom = lastAlpha; alphaTo = alpha; fadeAt = frame;
            }
        }
        oldOrder = order; lastAlpha = alpha;
        if (visible && wasVisible) {
            for (int j = 0; j < count; ++j) {
                const double dx = vertices[j].X - previous[j].X, dy = vertices[j].Y - previous[j].Y;
                const double d2 = dx*dx + dy*dy;
                if (d2 > maxStep2) { maxStep2 = d2; moveAt = frame; }
            }
        }
        wasVisible = visible;
        if (!visible || !count) return;
        previous.assign(vertices, vertices + count);
        const auto* keys = m.GetDrawableVertexIndices(i);
        const int n = m.GetDrawableVertexIndexCount(i);
        if (n % 3) throw Error("invalid triangle index count");
        if (winding.empty()) winding.resize(n/3);
        int flips = 0;
        const auto* uv = m.GetDrawableVertexUvs(i);
        double x0 = INFINITY, y0 = INFINITY, x1 = -INFINITY, y1 = -INFINITY;
        for (int k = 0; k < n; k += 3) {
            if (keys[k] >= count || keys[k+1] >= count || keys[k+2] >= count)
                throw Error("invalid vertex index");
            const auto& a = vertices[keys[k]];
            const auto& b = vertices[keys[k+1]];
            const auto& c = vertices[keys[k+2]];
            const double area2 = double(b.X-a.X)*(c.Y-a.Y) - double(b.Y-a.Y)*(c.X-a.X);
            if (std::abs(area2) < 1e-12) continue;
            const int sign = area2 > 0 ? 1 : -1;
            if (!winding[k/3]) winding[k/3] = sign;
            if (sign == winding[k/3]) continue;
            ++flips;
            for (int t = k; t < k+3; ++t) {
                const double x = uv[keys[t]].X, y = 1.0 - uv[keys[t]].Y;
                x0 = std::min(x0, x); x1 = std::max(x1, x);
                y0 = std::min(y0, y); y1 = std::max(y1, y);
            }
        }
        if (flips > reversed) {
            reversed = flips; reversedAt = frame; texture = m.GetDrawableTextureIndex(i);
            left = x0; top = y0; right = x1; bottom = y1;
        }
    }

    void report(const char* id) const {
        auto mark = [id](const char* kind, int frame, double value, double before=0, double after=0) {
            std::cout << "MARK\t" << id << "\t" << kind << "\t" << frame << "\t" << value
                      << "\t" << before << "\t" << after << "\n";
        };
        if (maxStep2 > 1e-12) mark("movement", moveAt, std::sqrt(maxStep2));
        const double jump = std::abs(alphaTo-alphaFrom);
        if (jump > 1e-6) mark("opacity", fadeAt, jump, alphaFrom, alphaTo);
        for (auto x : visibility) mark("visibility", x.frame, nVisibility, x.before, x.after);
        for (auto x : orders) mark("draw_order", x.frame, nOrders, x.before, x.after);
        if (reversed) {
            std::cout << "MARK\t" << id << "\treversed_triangles\t" << reversedAt << "\t"
                      << reversed << "\t" << texture << "\t" << left << "," << top << ","
                      << right << "," << bottom << "\n";
        }
    }
};

struct MeshSample {
    std::vector<Vertex> first;
    double maxDistance2 = 0, minAlpha = INFINITY, maxAlpha = -INFINITY;

    void observe(const CubismModel& m, int i, int frame, Delta* delta, const int* orders) {
        const double alpha = m.GetDrawableOpacity(i);
        if (!std::isfinite(alpha)) throw Error("nonfinite drawable opacity");
        minAlpha = std::min(minAlpha, alpha);
        maxAlpha = std::max(maxAlpha, alpha);
        const int count = m.GetDrawableVertexCount(i);
        const auto* vertices = m.GetDrawableVertexPositions(i);
        const bool visible = alpha > 1e-6 && m.GetDrawableDynamicFlagIsVisible(i);
        for (int j = 0; j < count; ++j) {
            const double x = vertices[j].X, y = vertices[j].Y;
            if (!std::isfinite(x) || !std::isfinite(y)) throw Error("nonfinite drawable vertex");
            if (!visible || first.empty()) continue;
            const double dx = x - first[j].X, dy = y - first[j].Y;
            maxDistance2 = std::max(maxDistance2, dx * dx + dy * dy);
        }
        if (visible && count && first.empty()) first.assign(vertices, vertices + count);
        if (delta) delta->scan(m, i, frame, visible, alpha, vertices, count, orders[i]);
    }
};

static void sample(CubismModel& m, CubismMotion* clip, const std::string& file, bool trace) {
    auto duration = clip->GetLoopDuration();
    if (!std::isfinite(duration) || duration <= 0 || duration > 3600)
        throw Error("invalid duration or beyond probe limit (1 hour)");
    CubismMotionManager queue;
    queue.SetEventCallback([](const CubismMotionQueueManager*, const csmString&, void*) {});
    queue.StartMotionPriority(clip, false, 3);
    const int n = m.GetParameterCount();
    std::vector<float> low(n, INFINITY), high(n, -INFINITY);
    std::vector<MeshSample> meshes(m.GetDrawableCount());
    std::vector<Delta> deltas(trace ? m.GetDrawableCount() : 0);
    const int steps = std::max(2, static_cast<int>(std::ceil(duration * 30)));
    for (int frame = 0; frame <= steps; ++frame) {
        m.LoadParameters();
        queue.UpdateMotion(&m, frame == 0 ? 0.0f : duration / steps);
        m.Update();
        const int* orders = trace ? Live2D::Cubism::Core::csmGetDrawableDrawOrders(m.GetModel()) : nullptr;
        if (trace && !orders && !meshes.empty()) throw Error("drawable draw orders unavailable");
        for (int i = 0; i < m.GetDrawableCount(); ++i)
            meshes[i].observe(m, i, frame, trace ? &deltas[i] : nullptr, orders);
        for (int i = 0; i < n; ++i) {
            const float x = m.GetParameterValue(i);
            if (!std::isfinite(x)) throw Error("nonfinite parameter");
            low[i] = std::min(low[i], x);
            high[i] = std::max(high[i], x);
        }
    }
    int visible = 0, moved = 0, faded = 0;
    double distance2 = 0, alphaRange = 0;
    for (const auto& mesh : meshes) {
        if (mesh.first.empty()) continue;
        ++visible;
        if (mesh.maxDistance2 > 1e-12) ++moved;
        if (mesh.maxAlpha - mesh.minAlpha > 1e-6) ++faded;
        distance2 = std::max(distance2, mesh.maxDistance2);
        alphaRange = std::max(alphaRange, mesh.maxAlpha - mesh.minAlpha);
    }
    if (trace) {
        std::cout << std::setprecision(9) << "CLIP\t" << file << "\t" << duration << "\t"
                  << steps << "\t" << m.GetCanvasWidth() << "\n";
        for (int i = 0; i < m.GetDrawableCount(); ++i)
            deltas[i].report(m.GetDrawableId(i)->GetString().GetRawString());
        std::cout << std::setprecision(5);
    }
    std::cout << "PLAY " << file << " samples=" << steps + 1
              << " visible=" << visible << " moved=" << moved << " maxShift=" << std::sqrt(distance2)
              << " faded=" << faded << " maxAlphaRange=" << alphaRange;
    if (!moved && !faded) std::cout << " WARN:no-visible-mesh-change";
    bool changed = false;
    for (int i = 0; i < n; ++i) {
        if (high[i] - low[i] <= 1e-6f) continue;
        changed = true;
        std::cout << " " << m.GetParameterId(i)->GetString().GetRawString()
                  << "=[" << low[i] << "," << high[i] << "]";
    }
    if (!changed) std::cout << " WARN:no-varying-parameters";
    std::cout << std::endl;
}

static int probe(const fs::path& path, bool trace) {
    auto root = path.parent_path();
    auto manifest = readAsset(root, path.filename());
    checkJson(manifest);
    CubismModelSettingJson settings(manifest.data(), manifest.size());
    auto data = readAsset(root, settings.GetModelFileName());
    auto* moc = CubismMoc::Create(data.data(), data.size(), true);
    if (!moc) throw Error("MOC consistency / Core version");
    auto* m = moc->CreateModel();
    if (!m) throw Error("model creation failed");
    std::cout << "CORE " << Live2D::Cubism::Core::csmGetVersion() << " parameters=" << m->GetParameterCount()
              << " drawables=" << m->GetDrawableCount() << std::endl;
    std::cout << std::setprecision(9);
    for (int i = 0; i < m->GetParameterCount(); ++i) {
        std::cout << "PARAM\t" << m->GetParameterId(i)->GetString().GetRawString() << "\t"
                  << m->GetParameterMinimumValue(i) << "\t" << m->GetParameterMaximumValue(i)
                  << "\t" << m->GetParameterDefaultValue(i) << "\n";
    }
    std::cout << std::setprecision(5);
    m->SaveParameters();
    int faces = 0, clips = 0, passed = 0;
    for (int i = 0; i < settings.GetExpressionCount(); ++i) {
        const std::string file = settings.GetExpressionFileName(i);
        try {
            auto bytes = readAsset(root, file);
            checkJson(bytes);
            auto* ex = CubismExpressionMotion::Create(bytes.data(), bytes.size());
            if (!ex) throw Error("expression load failed");
            ACubismMotion::Delete(ex);
            ++faces;
        } catch (const std::exception& e) {
            std::cerr << "FAIL " << file << " " << e.what() << "\n";
        }
    }
    for (int i = 0; i < settings.GetMotionGroupCount(); ++i) {
        const auto* group = settings.GetMotionGroupName(i);
        for (int j = 0; j < settings.GetMotionCount(group); ++j) {
            ++clips;
            const std::string file = settings.GetMotionFileName(group, j);
            try {
                auto bytes = readAsset(root, file);
                std::unique_ptr<CubismMotion, decltype(&ACubismMotion::Delete)> clip(
                    CubismMotion::Create(bytes.data(), bytes.size(), nullptr, nullptr, true),
                    &ACubismMotion::Delete);
                if (!clip) throw Error("motion parse / consistency");
                const auto in = settings.GetMotionFadeInTimeValue(group, j);
                const auto out = settings.GetMotionFadeOutTimeValue(group, j);
                if (in >= 0) clip->SetFadeInTime(in);
                if (out >= 0) clip->SetFadeOutTime(out);
                sample(*m, clip.get(), file, trace);
                ++passed;
            } catch (const std::exception& e) {
                std::cerr << "FAIL " << file << " " << e.what() << "\n";
            }
        }
    }
    const int total = settings.GetExpressionCount();
    std::cout << "RESULT expressions=" << faces << "/" << total
              << " motions=" << passed << "/" << clips << std::endl;
    moc->DeleteModel(m);
    CubismMoc::Delete(moc);
    return (faces == total && passed == clips) ? 0 : 1;
}

int main(int argc, char** argv) {
    if (argc != 2 && !(argc == 3 && std::string(argv[2]) == "--events")) return 2;
    Heap heap;
    try {
        CubismFramework::StartUp(&heap);
        CubismFramework::Initialize();
        // Dispose() depends on a GPU renderer. This process exits after one model.
        return probe(fs::canonical(argv[1]), argc == 3);
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << std::endl;
        return 2;
    }
}
