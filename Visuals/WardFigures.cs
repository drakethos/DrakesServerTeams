using System;
using System.Collections.Generic;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// The figure in the middle of a Team Ward: one made in Blender in the style of the guard stone (Models/make_ward_kit.py), or the original
/// guard stone itself (read from the game, nothing shipped). Parts: figure_* the carved stone, glow_* the light in its
/// channels, plug_* the stone that fills them while the ward is off. A figure stands on any base (<see cref="WardBases"/>). A team picks its figure with <c>teams setfigure</c> or the admin window (TeamDefinition.Figure).
/// </summary>
public static class WardFigures
{
    public const string Default = "odin";

    /// <summary>The figures a team can choose, in the order the admin window shows them.</summary>
    public static readonly string[] Ids = { "odin", "wolf", "dragon", "raven", "stag", "bear", "serpent", "stone" };

    static readonly Dictionary<string, List<ModelBundle.ModelPart>> Cache = new();

    /// <summary>The guard stone's own meshes, noted from the vanilla prefab when the Team Ward is registered.</summary>
    internal static readonly List<(string Name, Mesh Mesh, Material[] Materials, Matrix4x4 Place)> Vanilla = new();

    /// <summary>One model part as a child object, wearing the game's materials.</summary>
    internal static GameObject AddPart(ModelBundle.ModelPart part, Transform parent, int layer)
    {
        var slots = new Material[part.Materials.Length];
        for (var i = 0; i < slots.Length; i++)
            slots[i] = WardBases.MaterialFor(part.Materials[i].name)!;
        var go = new GameObject(part.Name) { layer = layer };
        go.transform.SetParent(parent, false);
        go.transform.localPosition = part.Position;
        go.AddComponent<MeshFilter>().sharedMesh = part.Mesh;
        go.AddComponent<MeshRenderer>().sharedMaterials = slots;
        return go;
    }

    static GameObject? BuildVanilla(Transform ward)
    {
        if (Vanilla.Count == 0)
            return null;
        var holder = new GameObject("figure_stone_holder");
        holder.transform.SetParent(ward, false);
        foreach (var v in Vanilla)
        {
            var go = new GameObject(v.Name) { layer = ward.gameObject.layer };
            go.transform.SetParent(holder.transform, false);
            go.transform.localPosition = v.Place.GetColumn(3);
            go.transform.localRotation = v.Place.rotation;
            go.transform.localScale = v.Place.lossyScale;
            go.AddComponent<MeshFilter>().sharedMesh = v.Mesh;
            go.AddComponent<MeshRenderer>().sharedMaterials = v.Materials;
        }
        return holder;
    }

    /// <summary>The figure name in lower case; anything unknown is the default.</summary>
    public static string Normalize(string? id)
    {
        foreach (var s in Ids)
            if (string.Equals(s, id?.Trim(), StringComparison.OrdinalIgnoreCase))
                return s;
        return Default;
    }

    /// <summary>"Stone", "Wolf" ... for buttons.</summary>
    public static string Title(string id) => id.Length == 0 ? id : char.ToUpperInvariant(id[0]) + id.Substring(1);

    /// <summary>Put the figure's parts under a new child of the ward and return it, or null when the model or the ward materials are missing.</summary>
    public static GameObject? Build(Transform ward, string id)
    {
        id = Normalize(id);
        if (id == "stone")
            return BuildVanilla(ward);
        if (TeamWard.StoneMaterial == null || TeamWard.GlowMaterial == null)
            return null;
        if (!Cache.TryGetValue(id, out var parts))
        {
            if (!ModelBundle.TryLoadParts("figure_" + id, out parts, out var error))
            {
                TeamsNet.Warn($"Ward figure '{id}' not loaded ({error}).");
                return null;
            }
            Cache[id] = parts;
        }
        var holder = new GameObject("figure_" + id + "_holder");
        holder.transform.SetParent(ward, false);
        foreach (var part in parts)
            AddPart(part, holder.transform, ward.gameObject.layer);
        return holder;
    }
}
