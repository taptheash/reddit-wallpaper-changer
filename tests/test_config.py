def test_creates_default_config(config):
    assert config.config_path.exists()
    assert config.get("source.provider") == "mix"
    assert config.get("wallpaper.min_resolution") == [1920, 1080]


def test_dot_notation_get_and_set(config):
    config.set("source.unsplash.access_key", "abc")
    assert config.get("source.unsplash.access_key") == "abc"
    assert config.get("does.not.exist", "fallback") == "fallback"


def test_migrates_reddit_era_config(write_config):
    cfg = write_config({
        "reddit": {"subreddits": ["EarthPorn", "SkyPorn", "SomethingUnknown"],
                   "filter_nsfw": False},
        "wallpaper": {"rotation_interval_hours": 3, "min_resolution": [2560, 1440]},
    })
    assert cfg.get("source.queries") == ["landscape", "sky"]
    assert cfg.get("source.filter_nsfw") is False
    assert cfg.get("source.provider") == "mix"
    # User's other settings survive, and the old section is kept for rollback
    assert cfg.get("wallpaper.rotation_interval_hours") == 3
    assert "reddit" in cfg.config


def test_migration_with_no_known_subreddits_falls_back(write_config):
    cfg = write_config({"reddit": {"subreddits": ["NoSuchSub"]}})
    assert cfg.get("source.queries") == ["landscape"]


def test_already_migrated_config_is_left_alone(write_config):
    cfg = write_config({"source": {"provider": "wallhaven", "queries": ["fjord"]}})
    assert cfg.get("source.provider") == "wallhaven"
    assert cfg.get("source.queries") == ["fjord"]


def test_corrupt_config_falls_back_to_defaults(tmp_path):
    from config_manager import ConfigManager
    path = tmp_path / "config.json"
    path.write_text("{ not json")
    cfg = ConfigManager(config_path=str(path))
    assert cfg.get("source.provider") == "mix"
