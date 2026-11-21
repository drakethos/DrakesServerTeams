using HarmonyLib;

namespace DrakesServerTeams;

/// <summary>The local player's character exists: tell the server, which answers with team state.</summary>
[HarmonyPatch(typeof(Player), nameof(Player.OnSpawned))]
static class PlayerSpawnPatch
{
    static void Postfix(Player __instance)
    {
        try
        {
            if (__instance == Player.m_localPlayer)
                TeamsNet.OnLocalPlayerSpawned();
        }
        catch (System.Exception __guardEx)
        {
            global::DrakesServerTeams.Defense.ModGuard.PatchFailed("PlayerSpawnPatch.Postfix", __guardEx);
        }
    }
}
