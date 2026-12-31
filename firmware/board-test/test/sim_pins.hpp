// SPDX-License-Identifier: CERN-OHL-P-2.0
// The lines around U3 as resistors, for the command "joints". Set a joint open or a bridge, then read what the chip would read.
// Include it after core.hpp.
#pragma once
#include <map>
#include <set>
#include <utility>

struct SimPins {
    struct Pull {
        float volts, ohm;
    };
    std::map<int, Pull> outside = {  // what holds each line on the board: resistors, D+ of the chip, the serial adapter, and OE and the buzzer line, which the firmware keeps
        {4, {3.3f, 10e3f}}, {5, {0, 10e3f}}, {0, {3.3f, 10e3f}}, {41, {3.3f, 5.1e3f}}, {42, {3.3f, 5.1e3f}}, {9, {0, 10e3f}}, {20, {3.3f, 1.5e3f}}, {44, {3.3f, 1e3f}}, {43, {3.3f, 40}}, {21, {3.3f, 40}}, {2, {0, 40}},
        {1, {0, 50}},  // INT1 of U9, at rest
    };
    std::set<std::pair<int, int>> bridges;
    std::map<int, Pull> own;  // what the test does
    std::set<int> pulled, driven;
    bool u9 = true, obeys = true, restored = false, typing = false;

    ~SimPins() { restored = true; }
    void pull(int g, bool up) { own[g] = {up ? 3.3f : 0, 45e3f}, pulled.insert(g); }
    void low(int g) { own[g] = {0, 130}, driven.insert(g); }
    bool u9_release() {
        own.erase(41), own.erase(42);
        if (u9 && !obeys) return false;
        outside.erase(1);
        return true;
    }
    bool read(int g) {
        if (typing && g == 44 && driven.count(42)) return typing = false;  // one letter, just when SDA is low
        std::set<int> net = {g};  // all lines joined with this one
        for (size_t was = 0; was != net.size();) {
            was = net.size();
            for (auto [a, b] : bridges)
                if (net.count(a) || net.count(b)) net.insert(a), net.insert(b);
        }
        float amps = 0, siemens = 0;
        for (int k : net)
            for (auto *side : {&outside, &own})
                if (auto p = side->find(k); p != side->end()) amps += p->second.volts / p->second.ohm, siemens += 1 / p->second.ohm;
        const float v = siemens ? amps / siemens : 1.65f;
        undefined |= v > 0.825f && v < 2.475f;  // the data sheet promises nothing between a quarter and three quarters of 3.3 V
        return v > 1.65f;
    }
    bool undefined = false;
};
