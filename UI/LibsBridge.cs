using System;
using System.Reflection;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// Coexisting with RenameIt: RenameIt uses Shift+Use on pieces for its rename window, which is also how an admin opens a Team Ward's settings.
/// DrakeModsLibs (compiled into this mod, and into RenameIt) keeps one shared list of pieces that have their own Shift+Use menu; we add the
/// Team Ward to it. Without RenameIt the claim simply goes unused.
/// </summary>
static class LibsBridge
{
    public static bool Registered { get; private set; }

    public static void TryRegister()
    {
        try
        {
            DrakeModsLibs.API.PieceInteractionClaims.Register("DrakesServerTeams",
                piece => piece != null && piece.gameObject.name.StartsWith(TeamWard.PrefabName, StringComparison.Ordinal));
            Registered = true;
        }
        catch (Exception ex)
        {
            TeamsNet.Warn($"Could not register the Team Ward with DrakeModsLibs: {ex.Message}");
        }
    }
}
