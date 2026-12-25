using BepInEx.Configuration;
using UnityEngine;
using BepInEx.Logging;
using DrakeModsLibs.Sync;

namespace DrakesServerTeams;

/// <summary>
/// Synced settings go through <see cref="DrakeConfigSync"/>: the server's value reaches clients and only admins can change it. The same
/// sync turns away players who don't have the mod. Server-side settings are plain entries; only the machine that stores the files reads them.
/// </summary>
public static class TeamsConfig
{
    const int SyncedEntries = 16;

    static ConfigEntry<bool> _lock = null!;
    static ConfigEntry<AssignmentMode> _assignmentMode = null!;
    static ConfigEntry<bool> _playersCanSwitch = null!;
    static ConfigEntry<bool> _moveToSpawn = null!;
    static ConfigEntry<bool> _stonesExperimental = null!;
    static ConfigEntry<bool> _firstJoinPicker = null!;
    static ConfigEntry<BepInEx.Configuration.KeyboardShortcut> _panelKey = null!;
    static ConfigEntry<bool> _wardAdminOnly = null!;
    static ConfigEntry<bool> _wardProtectBuild = null!;
    static ConfigEntry<bool> _wardProtectChests = null!;
    static ConfigEntry<bool> _wardProtectDoors = null!;
    static ConfigEntry<float> _wardRadius = null!;
    static ConfigEntry<bool> _showNameColor = null!;
    static ConfigEntry<bool> _showIcon = null!;
    static ConfigEntry<bool> _showGlow = null!;
    static ConfigEntry<float> _glowRange = null!;
    static ConfigEntry<float> _glowIntensity = null!;
    static ConfigEntry<bool> _showGraveMarker = null!;
    static ConfigEntry<float> _stampSweepSeconds = null!;
    static ConfigEntry<int> _purgeAfterDays = null!;
    static ConfigEntry<bool> _logTeamChanges = null!;

    public static AssignmentMode AssignmentMode => _assignmentMode.Value;
    /// <summary>PlayerChoice only: may a player who already has a team move to another one themself?</summary>
    public static bool PlayersCanSwitchTeams => _playersCanSwitch.Value;
    /// <summary>Other players' names are drawn in their team color.</summary>
    public static bool ShowNameColor => _showNameColor.Value;
    /// <summary>The team icon floats above other players' names.</summary>
    public static bool ShowIcon => _showIcon.Value;
    /// <summary>A soft team-colored light around players.</summary>
    public static bool ShowGlow => _showGlow.Value;
    public static float GlowRange => _glowRange.Value;
    /// <summary>How bright the team glow is (light intensity).</summary>
    public static float GlowIntensity => _glowIntensity.Value;
    /// <summary>Graves show the team of the player who died (light, icon, name color, hover line).</summary>
    public static bool ShowGraveMarker => _showGraveMarker.Value;
    /// <summary>Opens the admin panel (client setting). The console command "teams panel" does the same.</summary>
    public static BepInEx.Configuration.KeyboardShortcut PanelKey => _panelKey.Value;

    /// <summary>Change who sets teams. An admin's change reaches the server through the config sync, which checks admin rights there.</summary>
    public static void SetAssignmentMode(AssignmentMode mode) => _assignmentMode.Value = mode;

    /// <summary>Only admins can place a Team Ward.</summary>
    public static bool TeamWardAdminOnly => _wardAdminOnly.Value;
    /// <summary>Default for Team Wards: players outside the ward's team cannot place, remove or repair pieces inside it.</summary>
    public static bool WardProtectBuild => _wardProtectBuild.Value;
    /// <summary>Default: players outside the team cannot open chests inside the ward.</summary>
    public static bool WardProtectChests => _wardProtectChests.Value;
    /// <summary>Default: players outside the team cannot open doors inside the ward.</summary>
    public static bool WardProtectDoors => _wardProtectDoors.Value;
    public static float TeamWardRadius => _wardRadius.Value;
    /// <summary>PlayerChoice: a character that has no team is shown a picker window the first time it loads in.</summary>
    public static bool FirstJoinPicker => _firstJoinPicker.Value;
    /// <summary>Allow the experimental per-team start stones. Off by default: the game places them with a mid-game terrain edit that can leave seams.</summary>
    public static bool SpawnStonesExperimental => _stonesExperimental.Value;
    /// <summary>A character that gets its first team is moved to that team's spawn point (if it has one).</summary>
    public static bool MoveToSpawnOnFirstTeam => _moveToSpawn.Value;
    /// <summary>Server only. Minimum seconds between two passes that check every team-stamped piece.</summary>
    public static float StampSweepSeconds => _stampSweepSeconds.Value;
    /// <summary>Server only. Entries not seen for this many days are deleted. 0 keeps them forever.</summary>
    public static int PurgeAfterDays => _purgeAfterDays.Value;
    /// <summary>Server only. Log team changes (team names and character name, never IDs).</summary>
    public static bool LogTeamChanges => _logTeamChanges.Value;

    public static void Bind(ConfigFile config, ManualLogSource log)
    {
        // The first two numbers of the version have to match on the server and every client.
        var version = DrakesServerTeamsPlugin.Version.Split('-')[0].Split('.');
        var sync = DrakeConfigSync.Create(DrakesServerTeamsPlugin.GUID, DrakesServerTeamsPlugin.ModName, DrakesServerTeamsPlugin.Version, $"{version[0]}.{version[1]}.0");
        sync.ModRequired = true;
        _lock = sync.BindSynced(config, "8 Sync (server)", "8 Sync (server)", "LockSyncedConfig", true,
            "On: only admins can change the synced settings. Off: any player can. Leave it on.");

        _assignmentMode = sync.BindSynced(config, "1 Assignment", "1 Assignment", "AssignmentMode", AssignmentMode.AdminOnly,
            "How a character with no team gets one. AdminOnly: admin command or server API only. "
                + "PlayerChoice: the player picks a joinable team. AutoBalance: the server picks the joinable team with the fewest members.");
        _playersCanSwitch = sync.BindSynced(config, "1 Assignment", "1 Assignment", "PlayersCanSwitchTeams", false,
            "PlayerChoice only. Off: a player picks a team once and after that only an admin (or the server API) moves them. "
                + "On: players may switch to another joinable team themselves (a Locked team still keeps them). "
                + "Pieces keep the team they were built under either way.");

        _firstJoinPicker = sync.BindSynced(config, "1 Assignment", "1 Assignment", "FirstJoinPicker", true,
            "PlayerChoice only: a character with no team gets a window listing the joinable teams the first time it loads in. "
                + "The server remembers that it was shown (members.json), so it does not come back every login; 'teams join <team>' and 'teams pick' still work.");
        _stonesExperimental = sync.BindSynced(config, "7 Experimental", "7 Experimental", "SpawnStonesExperimental", false,
            "EXPERIMENTAL, can damage a world. Allows 'teams spawnstones <team> on': a copy of the start stones at a team's spawn point. The game places it "
                + "with a mid-game terrain edit that can leave seams and height jumps between zones, and it is saved in the world. Leave this off on any world you care about.");
        _moveToSpawn = sync.BindSynced(config, "1 Assignment", "1 Assignment", "MoveToSpawnOnFirstTeam", true,
            "On: a character that gets its first team is moved to that team's spawn point (when the team has one). "
                + "Off: it stays where it is, and the team spawn point only applies from the next respawn.");

        _showNameColor = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamNameColor", true,
            "Names above other players are drawn in their team color.");
        _showIcon = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamIcon", true,
            "The team's faction icon (set per team in teams.json: shield, circle, diamond, star, cross) floats above other players' names.");
        _showGlow = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamGlow", true,
            "A soft light in the team color around every player who has a team.");
        _glowRange = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamGlowRange", 3.5f,
            "How far the team glow reaches (meters).", new AcceptableValueRange<float>(1f, 12f));
        _glowIntensity = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamGlowIntensity", 2f,
            "How bright the team glow is. Raise it for dark servers, lower it for a subtle tint.", new AcceptableValueRange<float>(0.2f, 6f));
        _showGraveMarker = sync.BindSynced(config, "4 Visuals", "4 Visuals", "TeamGraveMarker", true,
            "A grave shows the team of the player who died: team-colored light, icon and name, and the team name when you look at it.");

        _panelKey = config.Bind("6 Admin panel", "PanelKey", new BepInEx.Configuration.KeyboardShortcut(KeyCode.F6),
            "Key that opens the admin panel (also: the console command 'teams panel'). Only admins can change anything in it.");
        _wardAdminOnly = sync.BindSynced(config, "5 Team Ward", "5 Team Ward", "TeamWardAdminOnly", true,
            "Only admins can place a Team Ward (the piece is in the Hammer's Misc tab).");
        _wardProtectBuild = sync.BindSynced(config, "5 Team Ward", "5 Team Ward", "ProtectBuild", true,
            "Default for every Team Ward: only its team can place, remove or repair pieces inside it. A single ward can override this (teams ward build on|off|inherit).");
        _wardProtectChests = sync.BindSynced(config, "5 Team Ward", "5 Team Ward", "ProtectChests", true,
            "Default: only the ward's team can open chests inside it. Per ward override: teams ward chests on|off|inherit.");
        _wardProtectDoors = sync.BindSynced(config, "5 Team Ward", "5 Team Ward", "ProtectDoors", false,
            "Default: only the ward's team can open doors inside it. Off by default so raiders can walk in through open doors while chests stay safe. Per ward override: teams ward doors on|off|inherit.");
        _wardRadius = config.Bind("5 Team Ward", "TeamWardRadius", 32f,
            new ConfigDescription("How far a Team Ward reaches (meters). Read at startup; restart the game after changing it.", new AcceptableValueRange<float>(5f, 100f)));

        _stampSweepSeconds = config.Bind("3 Piece teams (server)", "StampSweepSeconds", 60f,
            new ConfigDescription(
                "Server only. Wards, chests and doors carry the team they were built under, written and signed by the server. "
                + "The server re-checks every one of them at most this often: it stamps pieces built before the mod and removes stamps it did not sign. "
                + "Only runs while a mod that uses piece teams (LockSmith) is installed.",
                new AcceptableValueRange<float>(10f, 3600f)));

        _purgeAfterDays = config.Bind("2 Privacy (server)", "PurgeAfterDays", 90,
            "Server only. Delete a stored player entry when that character has not joined for this many days. 0 = never.");
        _logTeamChanges = config.Bind("2 Privacy (server)", "LogTeamChanges", true,
            "Server only. Write team changes to the log (team names and character name, never IDs).");

        sync.AddLockingConfigEntry(_lock);
        sync.FinalizeBinding(log, SyncedEntries, () => _lock.Value);
    }
}
