from __future__ import annotations

import pytest

from ratecard import calendar, config, model, seed, validate


@pytest.fixture(scope="session")
def cfg():
    return config.load()


@pytest.fixture(scope="session")
def world():
    return seed.generate("small")


@pytest.fixture(scope="session")
def history(world):
    a = calendar.clean(world.occurrences, world.networks)
    return a[a.BROADCAST_MONTH <= "2026-12"].reset_index(drop=True)


@pytest.fixture(scope="session")
def card(history, world, cfg):
    return model.fit(history, world.networks, cfg)


@pytest.fixture(scope="session")
def results(history, world, cfg):
    return validate.run(history, world.networks, cfg, workers=2)
