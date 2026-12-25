using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// The mod's models: made in Blender (Models/*.glb), baked by Drakes Asset Forge into one Unity asset bundle (Models/models.bundle, see
/// Models/bake_bundle.py) that sits inside the DLL. For each model the bundle holds Unity meshes, one per part and material, and a short
/// description (part and material names, colors). No game art, textures, animation or skins.
/// </summary>
internal static class ModelBundle
{
    const string Resource = "DrakesServerTeams.Models.models.bundle";
    /// <summary>The description format of Forge's bake this reads (BakedModel.CurrentVersion).</summary>
    const int Version = 1;

    /// <summary>One piece of a model: its name, mesh, materials (one per submesh) and where its origin sits.</summary>
    internal sealed class ModelPart
    {
        public string Name = "";
        public Mesh Mesh = null!;
        public Material[] Materials = new Material[0];
        public Vector3 Position;
    }

    static AssetBundle? _bundle;
    static string _bundleError = "";

    static AssetBundle? Bundle()
    {
        if (_bundle != null || _bundleError.Length > 0)
            return _bundle;
        using var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream(Resource);
        if (stream == null)
        {
            _bundleError = "model bundle missing from the DLL";
            return null;
        }
        using var ms = new MemoryStream();
        stream.CopyTo(ms);
        _bundle = AssetBundle.LoadFromMemory(ms.ToArray());
        if (_bundle == null)
            _bundleError = "Unity could not open the model bundle";
        return _bundle;
    }

    /// <summary>A model that is a single part, and its materials (one per submesh), or false with a reason.</summary>
    public static bool TryLoad(string modelName, out Mesh? mesh, out Material[] materials, out string error)
    {
        var ok = TryLoadParts(modelName, out var parts, out error);
        mesh = ok ? parts[0].Mesh : null;
        materials = ok ? parts[0].Materials : new Material[0];
        return ok;
    }

    /// <summary>Every part of a model (the Team Ward is built from many named parts).</summary>
    public static bool TryLoadParts(string modelName, out List<ModelPart> parts, out string error)
    {
        parts = new List<ModelPart>();
        try
        {
            var bundle = Bundle();
            if (bundle == null)
            {
                error = _bundleError;
                return false;
            }
            var file = $"forge/models/{modelName}.glb";
            var text = bundle.LoadAsset<TextAsset>(file + ".json");
            if (text == null)
            {
                error = "not in the model bundle";
                return false;
            }
            var root = Json.Obj(Json.Parse(text.text));
            if (Json.Int(root, "version", 0) != Version)
            {
                error = "baked by another Asset Forge version";
                return false;
            }

            var places = new Dictionary<string, Vector3>();
            foreach (var o in Json.List(root, "nodes"))
            {
                var node = Json.Obj(o);
                var name = Json.Str(node, "name", "");
                var t = Json.List(node, "t");
                if (name.StartsWith("@", StringComparison.Ordinal) && t.Count >= 3)
                    places[name.Substring(1)] = new Vector3(Json.Num(t[0]), Json.Num(t[1]), Json.Num(t[2]));
            }

            var materials = Json.List(root, "materials");
            var list = Json.List(root, "parts");
            for (var i = 0; i < list.Count;)
            {
                var name = Json.Str(Json.Obj(list[i]), "name", "part" + i);
                var meshes = new List<Mesh>();
                var slots = new List<Material>();
                // a part with several materials is several meshes in a row with its name
                for (; i < list.Count && Json.Str(Json.Obj(list[i]), "name", "part" + i) == name; i++)
                {
                    var mesh = bundle.LoadAsset<Mesh>($"{file}/{i}.mesh");
                    if (mesh == null)
                    {
                        error = $"part {i} ({name}) is missing";
                        return false;
                    }
                    meshes.Add(mesh);
                    var m = Json.Int(Json.Obj(list[i]), "material", -1);
                    slots.Add(MakeMaterial(m >= 0 && m < materials.Count ? Json.Obj(materials[m]) : null));
                }
                places.TryGetValue(name, out var place);
                parts.Add(new ModelPart { Name = name, Mesh = Join(name, meshes), Materials = slots.ToArray(), Position = place });
            }
            error = parts.Count == 0 ? "no parts" : "";
            return parts.Count > 0;
        }
        catch (Exception ex)
        {
            error = ex.Message;
            return false;
        }
    }

    /// <summary>One mesh with a submesh per material.</summary>
    static Mesh Join(string name, List<Mesh> meshes)
    {
        if (meshes.Count == 1)
            return meshes[0];
        var pieces = new CombineInstance[meshes.Count];
        for (var i = 0; i < pieces.Length; i++)
            pieces[i] = new CombineInstance { mesh = meshes[i], transform = Matrix4x4.identity };
        var joined = new Mesh { name = name };
        joined.CombineMeshes(pieces, false, false);
        joined.RecalculateBounds();
        return joined;
    }

    static Shader? _shader;

    /// <summary>The game's piece shader (Shader.Find does not see every shader in the player build, so look among the loaded ones).</summary>
    static Shader PieceShader()
    {
        if (_shader != null)
            return _shader;
        foreach (var name in new[] { "Custom/Piece", "Standard", "Sprites/Default" })
        {
            var found = Shader.Find(name);
            if (found == null)
                foreach (var s in Resources.FindObjectsOfTypeAll<Shader>())
                    if (s != null && s.name == name)
                    {
                        found = s;
                        break;
                    }
            if (found != null)
                return _shader = found;
        }
        throw new InvalidOperationException("no usable shader found");
    }

    /// <summary>
    /// Flat colors only. glTF colors are linear; the game draws in gamma space, so convert to match what Blender showed. The ward's parts
    /// swap these for the game's own materials by name; the banners keep them (iron is the only metal, see make_team_banners.py).
    /// </summary>
    static Material MakeMaterial(Dictionary<string, object?>? def)
    {
        var name = Json.Str(def, "name", "Default");
        var m = new Material(PieceShader()) { name = name };
        var c = Json.List(def, "baseColor");
        m.color = c.Count >= 3
            ? new Color(Mathf.LinearToGammaSpace(Json.Num(c[0])), Mathf.LinearToGammaSpace(Json.Num(c[1])), Mathf.LinearToGammaSpace(Json.Num(c[2])), 1f)
            : Color.white;
        var (metal, rough) = name switch
        {
            "Wood" => (0f, 0.85f),
            "Leather" => (0f, 0.8f),
            "Iron" => (0.8f, 0.45f),
            _ => (0f, 1f),
        };
        if (m.HasProperty("_Glossiness"))
            m.SetFloat("_Glossiness", 1f - rough);
        if (m.HasProperty("_Metallic"))
            m.SetFloat("_Metallic", metal);
        return m;
    }
}
