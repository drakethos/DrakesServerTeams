using System;
using System.Collections.Generic;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// The figure in the middle of a Team Ward: the original guard stone (read from the game, nothing shipped), or one made in Blender in the same
/// style (wolf and dragon: Models/make_ward_kit.py; stag: Models/make_team_figures.py). Parts: figure_* the carved stone, glow_* the light in its
/// channels, plug_* the stone that fills them while the ward is off. A figure stands on any base (<see cref="WardBases"/>). A team picks its figure with <c>teams setfigure</c> or the admin window (TeamDefinition.Figure).
/// </summary>
public static class WardFigures
{
    public const string Default = "stone";

    /// <summary>The figures a team can choose, in the order the admin window shows them.</summary>
    public static readonly string[] Ids = { "stone", "wolf", "dragon", "stag", "freya", "thor" };

    /// <summary>Figures borrowed from the game's own statues (decorations in the Hammer's Statues tab): read from the prefab at runtime, nothing is shipped.</summary>
    static readonly Dictionary<string, string> Borrowed = new() { ["freya"] = "StatueFreya", ["thor"] = "StatueThor" };

        const float MaxHeight = 1.9f;   // the halos orbit above the figure
    const float MaxWidth = 1.3f;    // stays inside the capture ring

    static readonly Dictionary<string, List<GlbModel.ModelPart>> Cache = new();

    /// <summary>The guard stone's own meshes, noted from the vanilla prefab when the Team Ward is registered.</summary>
    internal static readonly List<(string Name, Mesh Mesh, Material[] Materials, Matrix4x4 Place)> Vanilla = new();

    /// <summary>How far below its origin a figure's feet are (the stag was modelled standing on the first ward's plinth).</summary>
    static float FeetAt(string id) => id == "stag" ? 0.21f : 0f;

    /// <summary>One model part as a child object, wearing the game's materials.</summary>
    internal static GameObject AddPart(GlbModel.ModelPart part, Transform parent, int layer)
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

    /// <summary>The figure name in lower case; anything unknown is the original stone.</summary>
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
        if (Borrowed.TryGetValue(id, out var prefabName))
            return BuildBorrowed(ward, id, prefabName);
        if (id == Default)
            return BuildVanilla(ward);
        if (TeamWard.StoneMaterial == null || TeamWard.GlowMaterial == null)
            return null;
        if (!Cache.TryGetValue(id, out var parts))
        {
            if (!GlbModel.TryLoadParts("figure_" + id, out parts, out var error))
            {
                TeamsNet.Warn($"Ward figure '{id}' not loaded ({error}).");
                return null;
            }
            Cache[id] = parts;
        }
        var holder = new GameObject("figure_" + id + "_holder");
        holder.transform.SetParent(ward, false);
        foreach (var part in parts)
            AddPart(part, holder.transform, ward.gameObject.layer).transform.localPosition += Vector3.down * FeetAt(id);
        return holder;
    }

    /// <summary>
    /// A statue from the game: its meshes (the nearest level of detail) with their own materials, scaled down to fit the plinth and
    /// stood on it. The materials are the game's, so there is no team tint on the stone; the ward's crystals and rune ring still carry the team color.
    /// </summary>
    static GameObject? BuildBorrowed(Transform ward, string id, string prefabName)
    {
        var prefab = ZNetScene.instance != null ? ZNetScene.instance.GetPrefab(prefabName) : null;
        if (prefab == null)
        {
            TeamsNet.Warn($"Ward figure '{id}': the game has no prefab '{prefabName}'.");
            return null;
        }
        var allowed = new HashSet<Renderer>();
        var lods = prefab.GetComponent<LODGroup>();
        if (lods != null && lods.lodCount > 0)
            foreach (var r in lods.GetLODs()[0].renderers)
                if (r != null)
                    allowed.Add(r);

        var holder = new GameObject("figure_" + id + "_holder");
        holder.transform.SetParent(ward, false);
        var any = false;
        var bounds = new Bounds();
        foreach (var mf in prefab.GetComponentsInChildren<MeshFilter>(true))
        {
            var mr = mf.GetComponent<MeshRenderer>();
            if (mr == null || mf.sharedMesh == null || (allowed.Count > 0 && !allowed.Contains(mr)))
                continue;
            var m = prefab.transform.worldToLocalMatrix * mf.transform.localToWorldMatrix;
            var go = new GameObject(mf.name);
            go.transform.SetParent(holder.transform, false);
            go.transform.localPosition = m.GetColumn(3);
            go.transform.localRotation = m.rotation;
            go.transform.localScale = m.lossyScale;
            go.AddComponent<MeshFilter>().sharedMesh = mf.sharedMesh;
            go.AddComponent<MeshRenderer>().sharedMaterials = mr.sharedMaterials;
            // size of the part in the prefab's space
            var b = TransformBounds(mf.sharedMesh.bounds, m);
            if (any)
                bounds.Encapsulate(b);
            else
                bounds = b;
            any = true;
        }
        if (!any)
        {
            UnityEngine.Object.Destroy(holder);
            return null;
        }
        var scale = Mathf.Min(1f, MaxHeight / Mathf.Max(0.01f, bounds.size.y), MaxWidth / Mathf.Max(0.01f, Mathf.Max(bounds.size.x, bounds.size.z)));
        holder.transform.localScale = Vector3.one * scale;
        // feet on the ground, centred
        holder.transform.localPosition = new Vector3(-bounds.center.x * scale, -bounds.min.y * scale, -bounds.center.z * scale);
        return holder;
    }

    static Bounds TransformBounds(Bounds b, Matrix4x4 m)
    {
        var result = new Bounds(m.MultiplyPoint3x4(b.center), Vector3.zero);
        for (var i = 0; i < 8; i++)
        {
            var corner = b.center + Vector3.Scale(b.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
            result.Encapsulate(m.MultiplyPoint3x4(corner));
        }
        return result;
    }
}
