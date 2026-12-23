using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using Jotunn.Configs;
using Jotunn.Entities;
using Jotunn.Managers;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>What a ward access check is being asked for. The caller sets it for the duration of its own check.</summary>
public enum WardKind
{
    /// <summary>Anything else (stations, beds, item stands ...): protected like a normal ward.</summary>
    Other,
    Build,
    Chest,
    Door,
}

/// <summary>
/// The Team Ward: a ward built at runtime from vanilla guard_stone (no art shipped). Obsidian look, glows in its team's color,
/// shows the team above it. Always on. Members of its team have access; everyone else is blocked from building and chests by
/// default, doors are a switch. Settings come from the server config, per ward overrides on the ward itself.
/// </summary>
public static class TeamWard
{
    public const string PrefabName = "TeamWard";
    public const string Display = "Team Ward";

    // Per ward overrides, stored on the ward's ZDO. 0 = use the global setting, 1 = on, 2 = off.
    public static readonly int BuildKey = "DrakesServerTeams_wardBuild".GetStableHashCode();
    public static readonly int ChestKey = "DrakesServerTeams_wardChests".GetStableHashCode();
    public static readonly int DoorKey = "DrakesServerTeams_wardDoors".GetStableHashCode();

    // Ward state shown by the model (server writes, everyone reads). Power: 0 = on (default), 1 = off. Capture: progress 0..1 and the
    // team that is taking the ward; the rune ring sweeps the captor's color around as the progress grows. The capture MECHANICS belong
    // to the War extension; Teams only draws what these say.
    public static readonly int PowerKey = "DrakesServerTeams_wardPower".GetStableHashCode();
    public static readonly int CaptureKey = "DrakesServerTeams_wardCapture".GetStableHashCode();
    public static readonly int CaptorKey = "DrakesServerTeams_wardCaptor".GetStableHashCode();

    /// <summary>The base under the figure, 1 to 3 (0 on the ward = never set = 1).</summary>
    public static readonly int TierKey = "DrakesServerTeams_wardTier".GetStableHashCode();

    public static int TierOf(PrivateArea area) => Mathf.Clamp(Zdo(area)?.GetInt(TierKey, 1) ?? 1, 1, WardBases.MaxTier);

    /// <summary>Server / extensions: give the ward another base (1 to 3). Everyone sees the new one rise out of the ground.</summary>
    public static bool SetTier(PrivateArea area, int tier)
    {
        var zdo = Zdo(area);
        if (zdo == null || tier < 1 || tier > WardBases.MaxTier)
            return false;
        zdo.Set(TierKey, tier);
        return true;
    }

    public static bool IsPowered(PrivateArea area) => (Zdo(area)?.GetInt(PowerKey, 0) ?? 0) == 0;

    /// <summary>0..1, how far an enemy has got capturing this ward.</summary>
    public static float CaptureProgress(PrivateArea area) => Mathf.Clamp01(Zdo(area)?.GetFloat(CaptureKey, 0f) ?? 0f);

    /// <summary>The team capturing the ward, or null.</summary>
    public static string? Captor(PrivateArea area)
    {
        var id = Zdo(area)?.GetString(CaptorKey, "") ?? "";
        return id.Length > 0 ? id : null;
    }

    /// <summary>Server / extensions: switch the ward on or off (off: stone closes over the channels and the light is gone).</summary>
    public static bool SetPower(PrivateArea area, bool on)
    {
        var zdo = Zdo(area);
        if (zdo == null)
            return false;
        zdo.Set(PowerKey, on ? 0 : 1);
        return true;
    }

    /// <summary>Server / extensions: show a capture in progress (0..1 by <paramref name="captorTeam"/>). 0 or no team clears it.</summary>
    public static bool SetCapture(PrivateArea area, float progress, string? captorTeam)
    {
        var zdo = Zdo(area);
        if (zdo == null)
            return false;
        var p = Mathf.Clamp01(progress);
        zdo.Set(CaptureKey, captorTeam == null ? 0f : p);
        zdo.Set(CaptorKey, p <= 0f || captorTeam == null ? "" : captorTeam);
        return true;
    }

    static readonly FieldInfo? AllAreas = AccessTools.Field(typeof(PrivateArea), "m_allAreas");
    static readonly FieldInfo? AreaView = AccessTools.Field(typeof(PrivateArea), "m_nview");

    /// <summary>Test tooling: pretend the local player is (not) an admin. Null = ask the game.</summary>
    internal static bool? AdminOverride;

    /// <summary>What the ward check running right now is for. Set by the patches around building, chests and doors.</summary>
    [ThreadStatic] internal static WardKind Kind;
    [ThreadStatic] static int _depth;

    internal static void Enter(WardKind kind)
    {
        if (_depth++ == 0)
            Kind = kind;
    }

    internal static void Leave()
    {
        if (_depth > 0 && --_depth == 0)
            Kind = WardKind.Other;
    }

    public static bool IsTeamWard(PrivateArea? area) =>
        area != null && area.gameObject.name.StartsWith(PrefabName, StringComparison.Ordinal);

    public static ZDO? Zdo(PrivateArea area) => (AreaView?.GetValue(area) as ZNetView)?.GetZDO();

    /// <summary>The team the ward was built under (server-signed stamp), or null for a neutral ward.</summary>
    public static string? TeamOf(PrivateArea area) => PieceTeams.ReadTeam(Zdo(area));

    public static bool LocalIsAdmin()
    {
        if (AdminOverride != null)
            return AdminOverride.Value;
        if (ZNet.instance == null)
            return false;
        if (ZNet.instance.IsServer() && !ZNet.instance.IsDedicated())
            return true; // the host
        return SynchronizationManager.Instance != null && SynchronizationManager.Instance.PlayerIsAdmin;
    }

    /// <summary>Is the protection for this kind on? Per ward value first, then the server's global setting.</summary>
    public static bool Protects(PrivateArea area, WardKind kind)
    {
        var zdo = Zdo(area);
        switch (kind)
        {
            case WardKind.Build:
                return Resolve(zdo, BuildKey, TeamsConfig.WardProtectBuild);
            case WardKind.Chest:
                return Resolve(zdo, ChestKey, TeamsConfig.WardProtectChests);
            case WardKind.Door:
                return Resolve(zdo, DoorKey, TeamsConfig.WardProtectDoors);
            default:
                return true;
        }
    }

    static bool Resolve(ZDO? zdo, int key, bool global)
    {
        var v = zdo?.GetInt(key, 0) ?? 0;
        return v == 1 ? true : v == 2 ? false : global;
    }

    /// <summary>
    /// Does the player get through this ward for the check in progress? Team members always; everyone else only for kinds the ward
    /// does not protect. (The vanilla creator and permitted-list rules are applied by the game before this.)
    /// </summary>
    public static bool Permits(PrivateArea area, long playerId)
    {
        var local = Player.m_localPlayer;
        if (local != null && local.GetPlayerID() == playerId && LocalIsAdmin())
            return true;
        var team = TeamOf(area);
        if (team != null && string.Equals(TeamsAPI.GetTeamId(playerId), team, StringComparison.OrdinalIgnoreCase))
            return true;
        return !Protects(area, Kind);
    }

    /// <summary>One line on what the ward protects: "build, chests" (doors are open) ...</summary>
    public static string Summary(PrivateArea area)
    {
        var parts = new List<string>();
        if (Protects(area, WardKind.Build)) parts.Add("build");
        if (Protects(area, WardKind.Chest)) parts.Add("chests");
        if (Protects(area, WardKind.Door)) parts.Add("doors");
        return parts.Count == 0 ? "nothing is protected from outsiders" : "outsiders are kept out of " + string.Join(", ", parts);
    }

    /// <summary>Every Team Ward currently loaded in the world.</summary>
    public static IEnumerable<PrivateArea> Loaded()
    {
        if (AllAreas?.GetValue(null) is not List<PrivateArea> areas)
            yield break;
        foreach (var a in areas)
            if (IsTeamWard(a))
                yield return a;
    }

    public static PrivateArea? Nearest(Vector3 point, float within)
    {
        PrivateArea? best = null;
        var bestD = within;
        foreach (var a in Loaded())
        {
            var d = Vector3.Distance(a.transform.position, point);
            if (d <= bestD)
            {
                bestD = d;
                best = a;
            }
        }
        return best;
    }

    // ---- the piece ---------------------------------------------------------------------------------------

    static bool _registered;

    /// <summary>Register the piece with Jotunn once the vanilla prefabs exist.</summary>
    internal static void Register()
    {
        PrefabManager.OnVanillaPrefabsAvailable += RegisterPiece;
    }

    /// <summary>The guard stone's own stone, and the light our channels wear (made from the game's rune glow).</summary>
    internal static Material? StoneMaterial, GlowMaterial;

    /// <summary>
    /// Get the clone ready for the ward kit: note the guard stone's meshes and materials (they are the "stone" figure) and switch its renderers
    /// off; <see cref="TeamWardVisual"/> puts the chosen figure and base on every ward. Colliders, the ward's area and effects stay as they were.
    /// Any problem keeps the vanilla look.
    /// </summary>
    static void ApplyModel(GameObject clone)
    {
        var vanilla = new List<MeshRenderer>();
        Material? stone = null, glow = null;
        foreach (var r in clone.GetComponentsInChildren<MeshRenderer>(true))
        {
            foreach (var m in r.sharedMaterials)
            {
                if (m == null)
                    continue;
                if (m.name.Contains("OdenGlow")) { glow = m; vanilla.Add(r); }
                else if (m.name.Contains("Oden_mat")) { stone = m; vanilla.Add(r); }
            }
        }
        if (stone == null || glow == null)
        {
            TeamsNet.Warn("Team Ward model: the guard stone's materials were not found; using the plain guard stone look.");
            return;
        }
        StoneMaterial = WardBases.Still(stone);
        // The game switches the glow on per ward and may leave the shared material dark, so ours is a copy that always takes a color.
        GlowMaterial = new Material(glow) { name = "Guardstone_OdenGlow_mat" };
        GlowMaterial.EnableKeyword("_EMISSION");
        GlowMaterial.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
        if (GlowMaterial.HasProperty("_EmissionMap"))
            GlowMaterial.SetTexture("_EmissionMap", null);
        if (GlowMaterial.HasProperty("_Color"))
            GlowMaterial.SetColor("_Color", new Color(0.05f, 0.05f, 0.05f, 1f));

        WardFigures.Vanilla.Clear();
        foreach (var r in vanilla)
        {
            var mf = r.GetComponent<MeshFilter>();
            if (mf == null || mf.sharedMesh == null || !r.enabled)
                continue;
            var mats = r.sharedMaterials;
            var glows = false;
            for (var i = 0; i < mats.Length; i++)
                if (mats[i] != null && mats[i].name.Contains("OdenGlow"))
                {
                    mats[i] = GlowMaterial;
                    glows = true;
                }
            WardFigures.Vanilla.Add((glows ? "stone_runes" : "stone_body", mf.sharedMesh, mats, clone.transform.worldToLocalMatrix * r.transform.localToWorldMatrix));
            r.enabled = false;
        }
        HasKit = WardFigures.Vanilla.Count > 0;
    }

    /// <summary>The guard stone was understood and its renderers are off: wards wear the kit.</summary>
    internal static bool HasKit;

    static void RegisterPiece()
    {
        if (_registered)
            return;
        _registered = true;
        PrefabManager.OnVanillaPrefabsAvailable -= RegisterPiece;
        try
        {
            var clone = PrefabManager.Instance.CreateClonedPrefab(PrefabName, "guard_stone");
            var piece = clone.GetComponent<Piece>();
            piece.m_name = "$piece_drakesteamward";
            piece.m_description = "$piece_drakesteamward_desc";
            var area = clone.GetComponent<PrivateArea>();
            area.m_name = Display;
            area.m_enabledByDefault = true;
            area.m_radius = TeamsConfig.TeamWardRadius;
            ApplyModel(clone);
            clone.AddComponent<TeamWardVisual>();

            LocalizationManager.Instance.GetLocalization().AddTranslation("English", new Dictionary<string, string>
            {
                ["piece_drakesteamward"] = Display,
                ["piece_drakesteamward_desc"] = "A ward that belongs to a team. Its team is free to build and use what is inside; others are kept out.",
            });

            PieceManager.Instance.AddPiece(new CustomPiece(clone, false, new PieceConfig
            {
                PieceTable = "Hammer",
                Category = "Misc",
                Requirements = new RequirementConfig[0],
            }));
        }
        catch (Exception ex)
        {
            TeamsNet.Warn($"Team Ward could not be registered: {ex.Message}");
        }
    }
}
