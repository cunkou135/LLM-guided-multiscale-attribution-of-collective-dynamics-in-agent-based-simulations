"""Fish movement with an optional capture rule applied after synchronous motion."""
import numpy as np

from .engine import FishModel, angle, speeds


class PredationFishModel(FishModel):
    protocol_version = "fish-3.1"

    def __init__(self, settings):
        super().__init__(settings)
        self.captures = []
        self.handling_left = np.zeros(len(self.predators), dtype=int)

    def step(self):
        digesting = self.handling_left > 0
        headings = [shark.heading for shark in self.predators]
        if self.flock:
            super().step()
            self._drift_during_handling(digesting, headings)
        else:
            self._step_without_fish()
        self.handling_left[digesting] -= 1
        self.shark_decisions["handling"] = digesting.astype(int).tolist()
        self.movement_fish = self.flock
        self.movement_decisions = self.decisions
        self.movement_input = self.last_input
        self.movement_contacts = self.contacts
        self.captures = self._captures()
        if self.captures:
            successful = {event["shark_id"] for event in self.captures}
            cooldown = self.settings["predator"]["handling_cooldown_steps"]
            for i, shark in enumerate(self.predators):
                if shark.unique_id in successful:
                    self.handling_left[i] = cooldown
            self._remove_captured_fish()

    def _drift_during_handling(self, digesting, headings):
        dt = self.settings["simulation"]["dt"]
        turn_limit = np.deg2rad(self.settings["predator"]["max_turn_deg"]) * dt
        for i in np.flatnonzero(digesting):
            shark = self.predators[i]
            # Keep the native motion draws. Replace the chase turn with a cruising turn.
            noise = self.shark_decisions["angle_noise"][i]
            shark.heading = float(angle(headings[i] + np.clip(noise, -turn_limit, turn_limit)))
            direction = np.array([np.cos(shark.heading), np.sin(shark.heading)])
            shark.position = np.asarray(self.last_input["shark_positions"][i]) + direction * self.shark_decisions["speed"][i] * dt
            self.targets[i] = -1
            self.shark_decisions["target"][i] = -1
            self.shark_decisions["h"][i] = self.shark_decisions["z"][i] = 0

    def _captures(self):
        radius = self.settings["predator"]["capture_radius"]
        if not radius or not self.flock or not self.predators:
            return []
        index = {agent.unique_id: i for i, agent in enumerate(self.flock)}
        winners = {}
        for k, (shark, target) in enumerate(zip(self.predators, self.targets, strict=True)):
            if target not in index:
                continue
            prey = index[target]
            old_fish = np.asarray(self.last_input["positions"][prey])
            old_shark = np.asarray(self.last_input["shark_positions"][k])
            relative = old_fish - old_shark
            change = (self.flock[prey].position - shark.position) - relative
            square = float(change @ change)
            fraction = float(np.clip(-(relative @ change) / square, 0, 1)) if square else 0.0
            distance = float(np.linalg.norm(relative + fraction * change))
            if distance > radius:
                continue
            proposal = (distance, shark.unique_id, fraction)
            if target not in winners or proposal < winners[target]:
                winners[int(target)] = proposal
        return [dict(shark_id=shark, fish_id=fish, distance=distance, step_fraction=fraction)
                for fish, (distance, shark, fraction) in sorted(winners.items())]

    def _remove_captured_fish(self):
        eaten = {event["fish_id"] for event in self.captures}
        survivors = [i for i, agent in enumerate(self.flock) if agent.unique_id not in eaten]
        for agent in self.flock:
            if agent.unique_id in eaten:
                agent.remove()
        self.flock = [self.flock[i] for i in survivors]
        remap = {old: new for new, old in enumerate(survivors)}
        self.contacts = [[remap[i], remap[j], episode] for i, j, episode in self.contacts
                         if i in remap and j in remap]
        self.decisions = {key: [values[i] for i in survivors] for key, values in self.decisions.items()}
        self.last_input = {**self.last_input, **{
            key: [self.last_input[key][i] for i in survivors]
            for key in ("positions", "headings", "source", "active")
        }}
        self.remaining = self.remaining[survivors]
        self.source = self.source[survivors]
        self.escape = self.escape[survivors]
        self.velocity = self.velocity[survivors]
        self.targets[np.isin(self.targets, tuple(eaten))] = -1
        self.captured += len(eaten)

    def _step_without_fish(self):
        config = self.settings
        f, dt = config["fish"], config["simulation"]["dt"]
        n = len(self.predators)
        self.last_input = dict(time=self.elapsed, positions=[], headings=[], source=[], active=[],
                               shark_positions=[p.position.tolist() for p in self.predators])
        self.targets = np.full(n, -1, dtype=int)
        speed, noise = [], []
        turn_limit = np.deg2rad(config["predator"]["max_turn_deg"]) * dt
        for shark in self.predators:
            eps = float(self.rng.normal(0, np.deg2rad(f["eta_theta"])))
            shark.heading = float(angle(shark.heading + np.clip(eps, -turn_limit, turn_limit)))
            v = float(speeds(self.rng, f["mu_p"], f["sigma_p"], 1)[0])
            shark.position += np.array([np.cos(shark.heading), np.sin(shark.heading)]) * v * dt
            speed.append(v)
            noise.append(eps)
        self.shark_decisions = dict(h=[0] * n, z=[0] * n, target=[-1] * n, speed=speed, angle_noise=noise)
        self.elapsed += dt

    def raw_frame(self):
        return {**super().raw_frame(), "captured_total": self.captured, "captures": self.captures,
                "handling_steps_left": self.handling_left.tolist()}
