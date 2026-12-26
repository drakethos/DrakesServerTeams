using System.Collections.Generic;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// The Team Ward's look and motion: the team's figure on the ward's base, light in the carved channels in the team's glow color, the team logo
/// and name floating above.
/// <para>
/// OFF: stone fills the channels; only the engraved path shows. ON: the stone is taken out from the ground up and the light beneath shows, with
/// a slow pulse running up it. A new tier: the light goes out, the old base sinks, the new one rises piece by piece with the figure on it, and
/// the light comes back from the ground up. An enemy capture (server-written progress, see <see cref="TeamWard.CaptureProgress"/>) opens the
/// rune ring and slowly changes it to the capturing team's color, clockwise from 12 o'clock.
/// </para>
/// Display only. The team, tier, power and capture come from the ward's ZDO, so every client sees the same thing.
/// All color changes go through per-renderer property blocks: the shared materials are never touched.
/// </summary>
public sealed class TeamWardVisual : MonoBehaviour
{
    const float RefreshSeconds = 0.5f;
    const float EmissionBoost = 1.4f;   // more than this and the color washes out: orange turns yellow, blue turns cyan
    const float PowerSeconds = 1.8f;
    const float BuildSeconds = 3.5f;
    static readonly int EmissionId = Shader.PropertyToID("_EmissionColor");

    sealed class Part
    {
        public Transform T = null!;
        public MeshRenderer R = null!;
        public int GlowSlot = -1;
        public Vector3 BasePos;
        public float Height;        // metres above the ground: when the light reaches it, and its place in the pulse
        public int Order;
    }

    /// <summary>A sheet of stone in the channels. Its triangles are sorted from the top down, so "open up to this height" is just drawing fewer of them.</summary>
    sealed class Plug
    {
        public MeshRenderer R = null!;
        public Mesh Mesh = null!;
        public int[] Triangles = null!;
        public float[] Heights = null!;     // of each triangle, falling
        public int Shown = -1;

        public void OpenUpTo(float height)
        {
            var n = 0;
            while (n < Heights.Length && Heights[n] > height)
                n++;
            if (n == Shown)
                return;
            Shown = n;
            R.enabled = n > 0;
            if (n > 0)
                Mesh.SetTriangles(Triangles, 0, n * 3, 0, false);
        }
    }

    readonly List<Part> _figureGlow = new(), _baseGlow = new(), _halos = new(), _runes = new();
    readonly List<Plug> _figurePlugs = new(), _basePlugs = new(), _runePlugs = new();
    MaterialPropertyBlock _block = null!;

    GameObject? _figureHolder;
    string _figure = "";
    WardBases.Built? _base, _oldBase;
    int _tier;
    float _growth = 1f;         // 0..1 through the base's build animation
    float _oldTop, _figureTop;
    Transform? _collider, _effect;
    Vector3 _colliderPos, _effectPos;

    PrivateArea? _area;
    ZNetView? _view;
    Light? _light;
    SpriteRenderer? _icon;
    TextMesh? _label;
    string _applied = "~";
    string _glowHex = "none";
    float _next, _painted = -1f;
    float _on = 1f;             // 0..1 how far the light has come up (animated)
    float _onTarget = 1f;
    const float Redo = -99f;     // not a height the light can have (-1 = all closed), so the next frame sets every plug again
    float _openAt = Redo;
    float _capture, _captureTarget;
    string _captor = "";
    TeamDefinition? _team;

    /// <summary>"team|glow|label|icon" for tests.</summary>
    public string Describe() =>
        $"{(_label != null ? _label.text : "")}|{_glowHex}|{(_icon != null && _icon.enabled ? "icon" : "none")}|{(_light != null && _light.enabled ? TeamIcons.ToHex(_light.color) : "none")}";

    /// <summary>"on|open 1.00|tier 1|plugs 0/6|captured 0/12|capture 0.00" for tests. plugs = sheets with any stone still in the channels.</summary>
    public string State()
    {
        int shown = 0, all = 0, lit = 0;
        foreach (var list in new[] { _figurePlugs, _basePlugs })
            foreach (var p in list)
            {
                all++;
                if (p.R != null && p.R.enabled)
                    shown++;
            }
        foreach (var r in _runes)
            if (r.Order < Mathf.CeilToInt(_capture * _runes.Count - 0.001f))
                lit++;
        return $"{(_onTarget > 0.5f ? "on" : "off")}|open {_on:0.00}|tier {_tier}{(_growth < 1f ? " rising" : "")}|plugs {shown}/{all}|captured {lit}/{_runes.Count}|capture {_capture:0.00}";
    }

    /// <summary>True when this ward wears the kit (otherwise the plain guard stone look is kept).</summary>
    public bool HasModel => _base != null;

    public int Tier => _tier;

    /// <summary>Which figure stands on this ward right now (see <see cref="WardFigures"/>), for tests.</summary>
    public string Figure => _figure;

    /// <summary>How many lit channel parts the figure has (0 for the borrowed statues), for tests.</summary>
    public int ChannelCount => _figureGlow.Count;

    /// <summary>For tests: how high the figure stands and what its channels look like to the game.</summary>
    public string DescribeChannels()
    {
        var list = new List<string> { $"figure at {(_figureHolder != null ? _figureHolder.transform.localPosition.y : -1f):0.00} (on {_on:0.00})" };
        foreach (var c in _figureGlow)
        {
            c.R.GetPropertyBlock(_block, Mathf.Max(0, c.GlowSlot));
            list.Add($"{c.R.gameObject.name} enabled {c.R.enabled} height {c.Height:0.00} glowSlot {c.GlowSlot} mat {c.R.sharedMaterials[Mathf.Max(0, c.GlowSlot)].shader.name} emission {_block.GetColor(EmissionId)}");
        }
        return string.Join(" || ", list);
    }

    bool Placed => _view != null && _view.IsValid();

    // ---- putting it together ---------------------------------------------------------------------------------

    static Part MakePart(MeshRenderer r, Transform root)
    {
        var part = new Part { T = r.transform, R = r, BasePos = r.transform.localPosition };
        var mats = r.sharedMaterials;
        for (var i = 0; i < mats.Length; i++)
            if (mats[i] != null && mats[i].name.Contains("OdenGlow"))
                part.GlowSlot = i;
        part.Height = part.BasePos.y + r.GetComponent<MeshFilter>().sharedMesh.bounds.center.y;
        return part;
    }

    static Plug MakePlug(MeshRenderer r)
    {
        var mf = r.GetComponent<MeshFilter>();
        var mesh = mf.mesh;     // this ward's own copy: its triangle list changes
        var tris = mesh.triangles;
        var verts = mesh.vertices;
        var n = tris.Length / 3;
        var heights = new float[n];
        var order = new int[n];
        for (var i = 0; i < n; i++)
        {
            // falling order: sort by the negated height
            heights[i] = -(verts[tris[i * 3]].y + verts[tris[i * 3 + 1]].y + verts[tris[i * 3 + 2]].y) / 3f;
            order[i] = i;
        }
        System.Array.Sort(heights, order);
        var sorted = new int[tris.Length];
        for (var i = 0; i < n; i++)
        {
            heights[i] = -heights[i];
            for (var k = 0; k < 3; k++)
                sorted[i * 3 + k] = tris[order[i] * 3 + k];
        }
        return new Plug { R = r, Mesh = mesh, Triangles = sorted, Heights = heights };
    }

    static void FreePlugs(List<Plug> plugs)
    {
        foreach (var p in plugs)
            if (p.Mesh != null)
                Destroy(p.Mesh);
        plugs.Clear();
    }

    void OnDestroy()
    {
        FreePlugs(_figurePlugs);
        FreePlugs(_basePlugs);
        FreePlugs(_runePlugs);
    }

    void ApplyFigure(string id)
    {
        id = WardFigures.Normalize(id);
        if (id == _figure && _figureHolder != null)
            return;
        if (_figureHolder != null)
            Destroy(_figureHolder);
        _figureGlow.Clear();
        FreePlugs(_figurePlugs);
        _figure = id;
        _figureHolder = WardFigures.Build(transform, id);
        if (_figureHolder == null)
            return;
        foreach (var r in _figureHolder.GetComponentsInChildren<MeshRenderer>(true))
        {
            var n = r.gameObject.name;
            if (n.StartsWith("plug_"))
                _figurePlugs.Add(MakePlug(r));
            else if (n.StartsWith("glow_") || n == "stone_runes")
                _figureGlow.Add(MakePart(r, _figureHolder.transform));
        }
        _openAt = Redo;
        _painted = -1f;
        PlaceFigure();
    }

    void ApplyBase(int tier, bool animate)
    {
        if (tier == _tier && _base != null)
            return;
        if (_oldBase != null)
            Destroy(_oldBase.Holder);
        _oldBase = null;
        _oldTop = _figureTop;
        if (_base != null)
        {
            if (animate)
            {
                _oldBase = _base;
                foreach (var c in _oldBase.Holder.GetComponentsInChildren<Collider>())
                    c.enabled = false;
            }
            else
                Destroy(_base.Holder);
        }
        _baseGlow.Clear();
        _halos.Clear();
        _runes.Clear();
        FreePlugs(_basePlugs);
        FreePlugs(_runePlugs);
        _tier = tier;
        _base = WardBases.Build(transform, tier, Placed);
        if (_base == null)
            return;
        foreach (var r in _base.Holder.GetComponentsInChildren<MeshRenderer>(true))
        {
            var n = r.gameObject.name;
            if (n.StartsWith("plug_"))
                _basePlugs.Add(MakePlug(r));
            else if (n.StartsWith("glow_"))
                _baseGlow.Add(MakePart(r, _base.Holder.transform));
            else if (n.StartsWith("halo_"))
                _halos.Add(MakePart(r, _base.Holder.transform));
            else if (n.StartsWith("runeplug_"))
                _runePlugs.Add(MakePlug(r));
            else if (n.StartsWith("rune_"))
            {
                var p = MakePart(r, _base.Holder.transform);
                p.Order = int.Parse(n.Substring(5));
                _runes.Add(p);
            }
        }
        // both lists in ring order, so a segment and its plug share an index
        _runes.Sort((a, b) => a.Order.CompareTo(b.Order));
        _runePlugs.Sort((a, b) => int.Parse(a.R.gameObject.name.Substring(9)).CompareTo(int.Parse(b.R.gameObject.name.Substring(9))));
        _openAt = Redo;
        _painted = -1f;
        if (animate)
        {
            _growth = 0f;
            _on = 0f;       // the light comes back when the base stands
            var piece = GetComponent<Piece>();
            if (piece != null && _view != null && _view.IsOwner())
                GameFields.PlayEffect(piece.m_placeEffect, transform.position, transform.rotation);
        }
        else
        {
            _growth = 1f;
            _figureTop = WardBases.Top(tier);
        }
        _base.SetGrowth(_growth);
        PlaceFigure();
    }

    /// <summary>The figure, the guard stone's collider and its light effects ride on top of the base.</summary>
    void PlaceFigure()
    {
        var up = Vector3.up * _figureTop;
        if (_figureHolder != null)
        {
            var p = _figureHolder.transform.localPosition;
            // borrowed statues have an offset of their own
            _figureHolder.transform.localPosition = new Vector3(p.x, _figureTop + FigureOffset(), p.z);
        }
        if (_collider != null)
            _collider.localPosition = _colliderPos + up;
        if (_effect != null)
            _effect.localPosition = _effectPos + up;
        var top = _figureTop + 2.25f;
        if (_label != null)
            _label.transform.localPosition = new Vector3(0f, top, 0f);
        if (_icon != null)
            _icon.transform.localPosition = new Vector3(0f, top + 0.55f, 0f);
    }

    float _figureOwnY;
    GameObject? _measured;

    float FigureOffset()
    {
        if (_measured != _figureHolder)
        {
            _measured = _figureHolder;
            _figureOwnY = _figureHolder!.transform.localPosition.y;
        }
        return _figureOwnY;
    }

    void Awake()
    {
        _block = new MaterialPropertyBlock();
        _area = GetComponent<PrivateArea>();
        _view = GetComponent<ZNetView>();
        foreach (var c in GetComponentsInChildren<MeshCollider>(true))
            if (!c.isTrigger && c.transform != transform)
            {
                _collider = c.transform;
                _colliderPos = _collider.localPosition;
                break;
            }
        if (_area != null && _area.m_enabledEffect != null && _area.m_enabledEffect.transform != transform)
        {
            _effect = _area.m_enabledEffect.transform;
            _effectPos = _effect.localPosition;
            if (_collider != null && _effect.IsChildOf(_collider))
                _effect = null;
        }
    }

    void Start() => Apply(force: true);

    // ---- motion ------------------------------------------------------------------------------------------------

    void Update()
    {
        if (Time.unscaledTime >= _next)
        {
            _next = Time.unscaledTime + RefreshSeconds;
            Apply(force: false);
        }
        if (Camera.main != null)
        {
            var rot = Camera.main.transform.rotation;
            if (_icon != null)
                _icon.transform.rotation = rot;
            if (_label != null)
                _label.transform.rotation = rot;
        }
        if (_base != null)
            Animate(Time.deltaTime);
        if (_light != null)
        {
            _light.enabled = TeamsConfig.ShowGlow && _team != null && _on > 0.02f;
            _light.intensity = TeamsConfig.GlowIntensity * 1.6f * _on;
        }
    }

    void Animate(float dt)
    {
        if (_growth < 1f)
        {
            _growth = Mathf.MoveTowards(_growth, 1f, dt / BuildSeconds);
            _base!.SetGrowth(_growth);
            _figureTop = Mathf.Lerp(_oldTop, WardBases.Top(_tier), Mathf.SmoothStep(0f, 1f, _growth / 0.6f));
            if (_oldBase != null)
            {
                var k = _growth / 0.45f;
                _oldBase.Holder.transform.localPosition = Vector3.down * (2.4f * k * k);
                if (k >= 1f)
                {
                    Destroy(_oldBase.Holder);
                    _oldBase = null;
                }
            }
            PlaceFigure();
        }
        else
            _on = Mathf.MoveTowards(_on, _onTarget, dt / PowerSeconds);
        _capture = Mathf.MoveTowards(_capture, _captureTarget, dt * 0.25f);   // slow, so a jump in progress still reads as a sweep

        // take the stone out of the channels up to this height: the light climbs from the ground to the top of the figure (or a tusk)
        var reach = _on <= 0f ? -1f : _on * 2.7f;
        if (Mathf.Abs(reach - _openAt) > 0.004f)
        {
            _openAt = reach;
            foreach (var p in _basePlugs)
                p.OpenUpTo(reach);
            foreach (var p in _figurePlugs)
                p.OpenUpTo(reach - _figureTop);
        }
        for (var i = 0; i < _runePlugs.Count; i++)
            _runePlugs[i].OpenUpTo(reach > WardBases.Top(_tier) || _capture * _runes.Count > i ? 99f : -1f);

        var t = Time.time;
        for (var i = 0; i < _halos.Count; i++)
        {
            var h = _halos[i];
            var size = Mathf.Clamp01((_on - 0.8f) * 5f);        // the crystals light last
            if (h.R.enabled != size > 0f)
                h.R.enabled = size > 0f;
            if (size <= 0f)
                continue;
            var orbit = Quaternion.AngleAxis(t * 16f, Vector3.up) * h.BasePos;
            orbit.y = h.BasePos.y + Mathf.Sin(t * 1.7f + i * 1.1f) * 0.07f;
            h.T.localPosition = orbit;
            h.T.localRotation = Quaternion.AngleAxis(t * 55f + i * 40f, Vector3.up);
            h.T.localScale = Vector3.one * size;
        }
        if (t - _painted > 0.05f || t < _painted)       // 20 Hz is plenty for a slow pulse
        {
            _painted = t;
            PaintGlow(t);
        }
    }

    /// <summary>The light in every channel: the team's glow color, brighter where the slow pulse passes on its way up.</summary>
    void PaintGlow(float t)
    {
        var glow = GlowColor(_team);
        void Paint(Part p, Color c)
        {
            if (p.GlowSlot < 0)
                return;
            _block.Clear();
            _block.SetColor(EmissionId, c);
            p.R.SetPropertyBlock(_block, p.GlowSlot);
        }
        float Pulse(float height) => _on * EmissionBoost * (0.75f + 0.45f * (0.5f + 0.5f * Mathf.Sin(Mathf.PI * 2f * (t * 0.35f - height / 2.4f))));
        foreach (var p in _baseGlow)
            Paint(p, glow * Pulse(p.Height));
        foreach (var p in _figureGlow)
            Paint(p, glow * Pulse(p.Height + _figureTop));
        foreach (var p in _halos)
            Paint(p, glow * EmissionBoost);
        var captor = _captor.Length > 0 ? TeamsAPI.GetTeam(_captor) : null;
        var taken = captor != null ? GlowColor(captor) : glow;
        foreach (var p in _runes)
        {
            var fill = Mathf.Clamp01(_capture * _runes.Count - p.Order);
            Paint(p, Color.Lerp(glow * Pulse(p.Height), taken * EmissionBoost, fill));
        }
    }

    /// <summary>A ward with no team glows like the vanilla one: a warm rune light.</summary>
    static Color GlowColor(TeamDefinition? team) => team != null ? TeamIcons.ParseColor(team.EffectiveGlowColor()) : new Color(1f, 0.55f, 0.2f);

    /// <summary>
    /// The game's own glow, pulse and flare effects of a ward only run while the ward's saved "enabled" flag is set (our patch makes IsEnabled
    /// say yes, but the effect object follows the flag). Set it, on the owner, so a Team Ward pulses light like the original.
    /// </summary>
    void EnsureEnabledFlag()
    {
        var view = _area != null ? _area.GetComponent<ZNetView>() : null;
        if (view == null || !view.IsValid() || !view.IsOwner())
            return;
        var zdo = view.GetZDO();
        if (zdo != null && !zdo.GetBool("enabled", false))
            zdo.Set("enabled", true);
    }

    /// <summary>The vanilla light effects (glow, pulse, flare, sparks) in the team's glow color, each keeping its own opacity.</summary>
    void TintEffects(Color glow)
    {
        foreach (var ps in GetComponentsInChildren<ParticleSystem>(true))
        {
            var r = ps.GetComponent<ParticleSystemRenderer>();
            var mat = r != null && r.sharedMaterial != null ? r.sharedMaterial.name : "";
            if (mat != "glow" && mat != "glow_pulse" && mat != "light_glow" && mat != "gnista")
                continue;
            var main = ps.main;
            var old = main.startColor.color;
            main.startColor = new Color(glow.r, glow.g, glow.b, old.a);
        }
    }

    void Apply(bool force)
    {
        if (_area == null)
            return;
        EnsureEnabledFlag();
        // the ghost in the player's hands shows what they are about to place: their own team's ward
        var teamId = Placed ? TeamWard.TeamOf(_area) ?? "" : Player.m_localPlayer != null ? TeamsAPI.GetTeamId(Player.m_localPlayer) ?? "" : "";
        var team = teamId.Length > 0 ? TeamsAPI.GetTeam(teamId) : null;
        var first = _applied == "~";
        _onTarget = TeamWard.IsPowered(_area) ? 1f : 0f;
        _captor = TeamWard.Captor(_area) ?? "";
        _captureTarget = _captor.Length == 0 ? 0f : TeamWard.CaptureProgress(_area);
        if (first)
        {
            // first look at this ward: show its state, do not animate into it
            _on = _onTarget;
            _capture = _captureTarget;
        }
        if (TeamWard.HasKit)
            ApplyBase(TeamWard.TierOf(_area), animate: !first && Placed);
        var key = team != null ? team.Id + team.Color + team.GlowColor + team.Icon + team.Logo + team.DisplayName + team.Figure : "";
        if (!force && key == _applied)
            return;
        _applied = key;
        _team = team;
        if (TeamWard.HasKit)
            ApplyFigure(team?.Figure ?? WardFigures.Default);
        _painted = -1f;
        if (team == null)
        {
            if (_light != null) _light.enabled = false;
            if (_icon != null) _icon.enabled = false;
            if (_label != null) _label.text = "";
            _glowHex = "none";
            return;
        }

        var color = TeamIcons.ParseColor(team.Color);
        var glow = TeamIcons.ParseColor(team.EffectiveGlowColor());
        _glowHex = TeamIcons.ToHex(glow);
        TintEffects(glow);

        if (_light == null)
        {
            var go = new GameObject("DrakesServerTeams_wardLight");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0f, 1.6f, 0f);
            _light = go.AddComponent<Light>();
            _light.type = LightType.Point;
            _light.shadows = LightShadows.None;
            _light.range = 9f;
        }
        _light.color = glow;

        if (_icon == null)
        {
            var go = new GameObject("DrakesServerTeams_wardIcon");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0f, 3.5f, 0f);
            go.transform.localScale = Vector3.one * 0.8f;
            _icon = go.AddComponent<SpriteRenderer>();
            _icon.sharedMaterial = new Material(Shader.Find("Sprites/Default"));
        }
        _icon.sprite = TeamLogos.GetSprite(team, out var tinted);
        _icon.color = tinted ? color : Color.white;
        _icon.enabled = TeamsConfig.ShowIcon;

        if (_label == null)
        {
            var go = new GameObject("DrakesServerTeams_wardLabel");
            go.transform.SetParent(transform, false);
            go.transform.localPosition = new Vector3(0f, 2.95f, 0f);
            _label = go.AddComponent<TextMesh>();
            _label.font = Font.CreateDynamicFontFromOSFont("Arial", 48);
            _label.anchor = TextAnchor.MiddleCenter;
            _label.alignment = TextAlignment.Center;
            _label.characterSize = 0.08f;
            _label.fontSize = 64;
            _label.fontStyle = FontStyle.Bold;
            var r = go.GetComponent<MeshRenderer>();
            if (r != null && _label.font != null)
                r.sharedMaterial = _label.font.material;
        }
        _label.text = team.DisplayName;
        _label.color = TeamsConfig.ShowNameColor ? color : Color.white;
        PlaceFigure();      // the label and icon float above whatever stands here
    }
}
