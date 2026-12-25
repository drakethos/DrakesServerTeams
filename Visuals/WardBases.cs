using System;
using System.Collections.Generic;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// The base a Team Ward's figure stands on, in three tiers: 1 fieldstone and stakes, 2 dressed stone and iron, 3 black marble with four great
/// tusks. Any figure stands on any base. The models come from Models/make_ward_kit.py; every surface wears the game's own material.
/// The tier is a number on the ward (<see cref="TeamWard.TierOf"/>); what an upgrade costs or means belongs to other mods (War).
/// </summary>
public static class WardBases
{
    public const int MaxTier = 3;

    /// <summary>Height of each base's top, where the figure stands (TOPS in make_ward_kit.py).</summary>
    static readonly float[] Tops = { 0f, 0.20f, 0.38f, 0.58f };

    static readonly Dictionary<int, List<ModelBundle.ModelPart>> Cache = new();

    public static float Top(int tier) => Tops[Mathf.Clamp(tier, 1, MaxTier)];

    /// <summary>One piece of a base that rises out of the ground on its own when the base is built.</summary>
    internal sealed class Group
    {
        public Transform T = null!;
        public float From, To;      // its share of the build animation, 0..1
        public float Height;        // how far below the ground it starts
    }

    internal sealed class Built
    {
        public GameObject Holder = null!;
        public readonly List<Group> Groups = new();

        /// <summary>Show the base at a moment of its build animation: 0 all in the ground, 1 finished.</summary>
        public void SetGrowth(float t)
        {
            foreach (var g in Groups)
            {
                var k = Mathf.Clamp01((t - g.From) / Mathf.Max(0.01f, g.To - g.From));
                k = 1f - (1f - k) * (1f - k) * (1f - k);
                g.T.localPosition = Vector3.down * ((1f - k) * g.Height);
                var shown = k > 0.001f;
                if (g.T.gameObject.activeSelf != shown)
                    g.T.gameObject.SetActive(shown);
            }
        }
    }

    /// <summary>Put the base under the ward, or null when the model is missing. Colliders only on a ward that is really placed.</summary>
    internal static Built? Build(Transform ward, int tier, bool colliders)
    {
        tier = Mathf.Clamp(tier, 1, MaxTier);
        if (!Cache.TryGetValue(tier, out var parts))
        {
            if (!ModelBundle.TryLoadParts("base_" + tier, out parts, out var error))
            {
                TeamsNet.Warn($"Ward base {tier} not loaded ({error}).");
                return null;
            }
            Cache[tier] = parts;
        }
        var built = new Built { Holder = new GameObject("base_" + tier + "_holder") };
        built.Holder.transform.SetParent(ward, false);
        var groups = new Dictionary<string, Group>();
        foreach (var part in parts)
        {
            var key = GroupOf(part.Name, tier);
            if (!groups.TryGetValue(key, out var g))
            {
                var holder = new GameObject("group_" + key);
                holder.transform.SetParent(built.Holder.transform, false);
                g = new Group { T = holder.transform };
                (g.From, g.To) = Timing(key);
                groups[key] = g;
                built.Groups.Add(g);
            }
            g.Height = Mathf.Max(g.Height, part.Position.y + part.Mesh.bounds.max.y + 0.05f);
            var go = WardFigures.AddPart(part, g.T, ward.gameObject.layer);
            if (colliders && (part.Name.StartsWith("stone_step") || part.Name.StartsWith("stone_post")))
            {
                var c = go.AddComponent<MeshCollider>();
                c.sharedMesh = part.Mesh;
                c.convex = true;
            }
        }
        return built;
    }

    /// <summary>Caps rise with their post, light and plugs with the stone they are in, the capture ring with the top step.</summary>
    static string GroupOf(string part, int tier)
    {
        var cut = part.IndexOf('_');
        var kind = cut < 0 ? part : part.Substring(0, cut);
        var rest = cut < 0 ? "" : part.Substring(cut + 1);
        switch (kind)
        {
            case "halo":
                return "halo";
            case "rune":
            case "runeplug":
                return "step" + (tier - 1);
            default:
                return rest.StartsWith("cap") && rest != "cap4" ? "post" + rest.Substring(3) : rest;
        }
    }

    static (float, float) Timing(string group)
    {
        var n = group.Length > 0 && char.IsDigit(group[group.Length - 1]) ? group[group.Length - 1] - '0' : 0;
        if (group.StartsWith("step"))
            return (0.12f * n, 0.12f * n + 0.35f);
        if (group.StartsWith("post"))
            return (0.45f + 0.08f * n, 0.76f + 0.08f * n);
        return group == "halo" ? (0.90f, 1f) : (0.30f, 0.60f);   // edging and loose rocks
    }

    // ---- the game's materials ------------------------------------------------------------------------------

    /// <summary>Material name in the models -> a game piece that wears it.</summary>
    static readonly Dictionary<string, string> Source = new()
    {
        ["stone_mat"] = "stone_wall_2x1",
        ["blackmarble"] = "blackmarble_2x1x1",
        ["metalwall"] = "iron_wall_2x2",
        ["woodpole2"] = "wood_pole2",
    };

    static readonly Dictionary<string, Material> Found = new();

    /// <summary>
    /// A copy that keeps its shape. The game's piece shader can push vertices about by where they are in the world, so walls look uneven; on our
    /// small fitted parts that pulls the iron caps off their pillars and the light out of its channels.
    /// </summary>
    internal static Material Still(Material m)
    {
        var copy = new Material(m) { name = m.name };
        foreach (var p in new[] { "_ValueNoiseVertex", "_RippleDistance", "_RippleSpeed" })
            if (copy.HasProperty(p))
                copy.SetFloat(p, 0f);
        return copy;
    }

    /// <summary>For tests: every number the shader of a kit material takes, as the game set it.</summary>
    internal static string DescribeMaterial(string slot)
    {
        var m = MaterialFor(slot);
        if (m == null)
            return "none";
        var list = new List<string> { m.name + " " + m.shader.name };
        for (var i = 0; i < m.shader.GetPropertyCount(); i++)
            if (m.shader.GetPropertyType(i) is UnityEngine.Rendering.ShaderPropertyType.Float or UnityEngine.Rendering.ShaderPropertyType.Range)
                list.Add($"{m.shader.GetPropertyName(i)}={m.GetFloat(m.shader.GetPropertyName(i)):0.###}");
        return string.Join(" ", list) + " keywords " + string.Join(",", m.shaderKeywords);
    }

    /// <summary>The game's material for a slot of our models. Anything not found falls back to the guard stone's own stone.</summary>
    internal static Material? MaterialFor(string slot)
    {
        if (slot.Contains("Glow"))
            return TeamWard.GlowMaterial;
        if (!Source.TryGetValue(slot, out var prefabName))
            return TeamWard.StoneMaterial;
        if (Found.TryGetValue(slot, out var known) && known != null)
            return known;
        var prefab = ZNetScene.instance != null ? ZNetScene.instance.GetPrefab(prefabName) : null;
        if (prefab != null)
            foreach (var r in prefab.GetComponentsInChildren<MeshRenderer>(true))
                foreach (var m in r.sharedMaterials)
                    if (m != null && string.Equals(m.name.Replace(" (Instance)", ""), slot, StringComparison.Ordinal))
                        return Found[slot] = Still(m);
        if (prefab != null)
            TeamsNet.Warn($"Ward base: the game's '{prefabName}' no longer has the material '{slot}'.");
        return TeamWard.StoneMaterial;
    }
}
