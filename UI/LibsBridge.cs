using System;
using System.Collections.Generic;
using System.Reflection;
using System.Threading;
using UnityEngine;

namespace DrakesServerTeams;

/// <summary>
/// Coexisting with RenameIt: RenameIt uses Shift+Use on pieces for its rename window, which is also how an admin opens a Team Ward's settings.
/// DrakeModsLibs (which RenameIt carries) keeps a small registry of pieces that have their own Shift+Use menu; we register the Team Ward there
/// without depending on Libs: without it nothing happens, and without RenameIt nothing needs to.
/// <para>
/// Drake mods now carry Libs inside their own DLL, and the copies share one store in AppDomain data. The claims list lives there as plain
/// .NET objects, so we add our claim to it directly. An old standalone DrakeModsLibs (1.0.x) keeps its own list instead: we register there by
/// reflection too.
/// </para>
/// </summary>
static class LibsBridge
{
    public const string Owner = "DrakesServerTeams";

    /// <summary>DrakeModsLibs' shared store (Runtime/LibsShared.StoreKey) and the claims key (API/PieceInteractionClaims).</summary>
    const string StoreKey = "DrakeModsLibs.Store.v1";
    const string ClaimsKey = "pieceClaims";
    const string RevisionKey = "rev";

    public static bool Registered { get; private set; }

    static readonly Func<Piece, bool> Claims =
        piece => piece != null && piece.gameObject.name.StartsWith(TeamWard.PrefabName, StringComparison.Ordinal);

    public static void TryRegister()
    {
        try
        {
            RegisterInSharedStore();
            Registered = true;
        }
        catch (Exception ex)
        {
            TeamsNet.Warn($"Could not register the Team Ward in the DrakeModsLibs store: {ex.Message}");
        }

        try
        {
            RegisterWithStandaloneLibs();
        }
        catch (Exception ex)
        {
            TeamsNet.Warn($"Could not register the Team Ward with DrakeModsLibs: {ex.Message}");
        }
    }

    /// <summary>
    /// Record shape (Libs Runtime/SharedRegistry): object[] { Assembly origin, object original, string owner, Func&lt;Piece, bool&gt; claims }.
    /// Libs copies rebuild their own entry from the shared fields because the origin is not one of them.
    /// </summary>
    static void RegisterInSharedStore()
    {
        var store = Store();
        List<object?[]> list;
        lock (store)
        {
            if (!store.TryGetValue(ClaimsKey, out var o) || o is not List<object?[]> existing)
                store[ClaimsKey] = existing = new List<object?[]>();
            list = existing;
        }
        lock (list)
        {
            list.RemoveAll(r => r.Length > 2 && string.Equals(r[2] as string, Owner, StringComparison.OrdinalIgnoreCase));
            list.Add(new object?[] { typeof(LibsBridge).Assembly, null, Owner, Claims });
        }
        BumpRevision(store);
    }

    /// <summary>Which mod claimed this piece, from the shared store ("not claimed" when none).</summary>
    public static string ClaimedBy(Piece? piece)
    {
        if (piece == null)
            return "not claimed";
        if (AppDomain.CurrentDomain.GetData(StoreKey) is not Dictionary<string, object> store)
            return "no store";
        object? o;
        lock (store)
            store.TryGetValue(ClaimsKey, out o);
        if (o is not List<object?[]> list)
            return "not claimed";
        lock (list)
        {
            foreach (var r in list)
            {
                if (r.Length > 3 && r[3] is Func<Piece, bool> f)
                {
                    try
                    {
                        if (f(piece))
                            return r[2] as string ?? "?";
                    }
                    catch
                    {
                        // a broken claim must never break a check
                    }
                }
            }
        }
        return "not claimed";
    }

    static Dictionary<string, object> Store()
    {
        // Libs locks the AppDomain object to create the store, so every party agrees on it.
        lock (AppDomain.CurrentDomain)
        {
            if (AppDomain.CurrentDomain.GetData(StoreKey) is not Dictionary<string, object> d)
            {
                d = new Dictionary<string, object>(StringComparer.Ordinal);
                AppDomain.CurrentDomain.SetData(StoreKey, d);
            }
            return d;
        }
    }

    /// <summary>Libs copies cache the registry until the revision cell (int[1]) changes.</summary>
    static void BumpRevision(Dictionary<string, object> store)
    {
        int[] cell;
        lock (store)
        {
            if (!store.TryGetValue(RevisionKey, out var o) || o is not int[] existing)
                store[RevisionKey] = existing = new int[1];
            cell = existing;
        }
        Interlocked.Increment(ref cell[0]);
    }

    static void RegisterWithStandaloneLibs()
    {
        foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
        {
            if (asm.GetName().Name != "DrakeModsLibs")
                continue;
            var register = asm.GetType("DrakeModsLibs.API.PieceInteractionClaims")?.GetMethod("Register", BindingFlags.Public | BindingFlags.Static);
            register?.Invoke(null, new object[] { Owner, Claims });
            return;
        }
    }
}
