using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;

namespace DrakesServerTeams;

/// <summary>
/// A small JSON reader and writer: the mod's own files (<see cref="TeamStore"/>) and the model descriptions in the bundle
/// (<see cref="ModelBundle"/>). Unity's JsonUtility writes "{}" for types in a plugin loaded at runtime. Objects are read and
/// written by public field; names must match exactly and unknown ones are skipped. Whole numbers stay exact (character ids).
/// </summary>
internal static class Json
{
    // ---- values: Dictionary, List, string, long, double, bool, null ----------------------------------------

    /// <exception cref="FormatException">Not valid JSON.</exception>
    public static object? Parse(string text)
    {
        var i = 0;
        try
        {
            var value = Value(text, ref i);
            Skip(text, ref i);
            if (i < text.Length)
                throw new FormatException("text after the end");
            return value;
        }
        catch (Exception ex) when (ex is IndexOutOfRangeException or ArgumentOutOfRangeException)
        {
            throw new FormatException("the JSON stops in the middle");
        }
        catch (FormatException ex)
        {
            throw new FormatException($"{ex.Message} (line {LineOf(text, i)})");
        }
    }

    public static Dictionary<string, object?>? Obj(object? o) => o as Dictionary<string, object?>;

    public static object? Get(Dictionary<string, object?>? o, string key) => o != null && o.TryGetValue(key, out var v) ? v : null;

    public static List<object?> List(Dictionary<string, object?>? o, string key) => Get(o, key) as List<object?> ?? new List<object?>();

    public static string Str(Dictionary<string, object?>? o, string key, string fallback) => Get(o, key) as string ?? fallback;

    public static float Num(object? o) => o switch { double d => (float)d, long l => l, _ => 0f };

    public static int Int(Dictionary<string, object?>? o, string key, int fallback) => Get(o, key) is { } v and (double or long) ? (int)Num(v) : fallback;

    static int LineOf(string text, int at)
    {
        var line = 1;
        for (var i = 0; i < at && i < text.Length; i++)
            if (text[i] == '\n')
                line++;
        return line;
    }

    static void Skip(string s, ref int i)
    {
        while (i < s.Length && (char.IsWhiteSpace(s[i]) || s[i] == '\uFEFF'))
            i++;
    }

    static object? Value(string s, ref int i)
    {
        Skip(s, ref i);
        switch (s[i])
        {
            case '{':
            {
                i++;
                var obj = new Dictionary<string, object?>();
                Skip(s, ref i);
                if (s[i] == '}')
                {
                    i++;
                    return obj;
                }
                while (true)
                {
                    Skip(s, ref i);
                    var key = String(s, ref i);
                    Skip(s, ref i);
                    if (s[i] != ':')
                        throw new FormatException("expected ':'");
                    i++;
                    obj[key] = Value(s, ref i);
                    Skip(s, ref i);
                    if (s[i] == '}')
                    {
                        i++;
                        return obj;
                    }
                    if (s[i] != ',')
                        throw new FormatException("expected ',' or '}'");
                    i++;
                }
            }
            case '[':
            {
                i++;
                var list = new List<object?>();
                Skip(s, ref i);
                if (s[i] == ']')
                {
                    i++;
                    return list;
                }
                while (true)
                {
                    list.Add(Value(s, ref i));
                    Skip(s, ref i);
                    if (s[i] == ']')
                    {
                        i++;
                        return list;
                    }
                    if (s[i] != ',')
                        throw new FormatException("expected ',' or ']'");
                    i++;
                }
            }
            case '"':
                return String(s, ref i);
        }
        foreach (var (word, value) in Words)
            if (string.CompareOrdinal(s, i, word, 0, word.Length) == 0)
            {
                i += word.Length;
                return value;
            }
        var start = i;
        while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0)
            i++;
        var number = s.Substring(start, i - start);
        if (long.TryParse(number, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out var whole))
            return whole;
        if (double.TryParse(number, NumberStyles.Float, CultureInfo.InvariantCulture, out var real))
            return real;
        throw new FormatException("expected a value");
    }

    static readonly (string, object?)[] Words = { ("true", true), ("false", false), ("null", null) };

    static string String(string s, ref int i)
    {
        if (s[i] != '"')
            throw new FormatException("expected a \"text\"");
        i++;
        var sb = new StringBuilder();
        while (s[i] != '"')
        {
            if (s[i] != '\\')
            {
                sb.Append(s[i++]);
                continue;
            }
            i++;
            switch (s[i])
            {
                case 'n': sb.Append('\n'); break;
                case 't': sb.Append('\t'); break;
                case 'r': sb.Append('\r'); break;
                case 'b': sb.Append('\b'); break;
                case 'f': sb.Append('\f'); break;
                case 'u':
                    if (!ushort.TryParse(s.Substring(i + 1, 4), NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out var code))
                        throw new FormatException("bad \\u code");
                    sb.Append((char)code);
                    i += 4;
                    break;
                default: sb.Append(s[i]); break;
            }
            i++;
        }
        i++;
        return sb.ToString();
    }

    // ---- objects, by public field ----------------------------------------------------------------------------

    /// <exception cref="FormatException">Not valid JSON, or a value of the wrong kind.</exception>
    public static T Read<T>(string text) where T : class =>
        (T)(Convert(Parse(text), typeof(T), "the file") ?? throw new FormatException("the file is empty"));

    static object? Convert(object? value, Type type, string name)
    {
        if (value == null)
            return type.IsValueType ? throw Wrong(name, type) : null;
        if (type == typeof(string))
            return value as string ?? throw Wrong(name, type);
        if (type == typeof(bool))
            return value is bool ? value : throw Wrong(name, type);
        if (type.IsPrimitive)
        {
            if (value is not (long or double))
                throw Wrong(name, type);
            try
            {
                return System.Convert.ChangeType(value, type, CultureInfo.InvariantCulture);
            }
            catch (OverflowException)
            {
                throw Wrong(name, type);
            }
        }
        if (typeof(IList).IsAssignableFrom(type))
        {
            var list = (IList)Activator.CreateInstance(type);
            foreach (var item in value as List<object?> ?? throw Wrong(name, type))
                list.Add(Convert(item, type.GetGenericArguments()[0], name));
            return list;
        }
        var fields = Obj(value) ?? throw Wrong(name, type);
        var result = Activator.CreateInstance(type);
        foreach (var field in Fields(type))
            if (fields.TryGetValue(field.Name, out var v) && !(v == null && field.FieldType.IsValueType))
                field.SetValue(result, Convert(v, field.FieldType, field.Name));
        return result;
    }

    static FormatException Wrong(string name, Type type) =>
        new($"\"{name}\" should be {(type == typeof(string) ? "a text" : type == typeof(bool) ? "true or false" : type.IsPrimitive ? "a number" : typeof(IList).IsAssignableFrom(type) ? "a [list]" : "an {object}")}");

    static FieldInfo[] Fields(Type type) => type.GetFields(BindingFlags.Public | BindingFlags.Instance);

    /// <summary>Compact JSON of an object's public fields.</summary>
    public static string Write(object? value)
    {
        var sb = new StringBuilder();
        Write(sb, value);
        return sb.ToString();
    }

    static void Write(StringBuilder sb, object? value)
    {
        switch (value)
        {
            case null:
                sb.Append("null");
                return;
            case string s:
                WriteString(sb, s);
                return;
            case bool b:
                sb.Append(b ? "true" : "false");
                return;
            case float f:
                sb.Append(float.IsNaN(f) || float.IsInfinity(f) ? "0" : f.ToString("R", CultureInfo.InvariantCulture));
                return;
            case double d:
                sb.Append(double.IsNaN(d) || double.IsInfinity(d) ? "0" : d.ToString("R", CultureInfo.InvariantCulture));
                return;
            case IList list:
                sb.Append('[');
                for (var i = 0; i < list.Count; i++)
                {
                    if (i > 0)
                        sb.Append(',');
                    Write(sb, list[i]);
                }
                sb.Append(']');
                return;
        }
        if (value.GetType().IsPrimitive)
        {
            sb.Append(System.Convert.ToString(value, CultureInfo.InvariantCulture));
            return;
        }
        sb.Append('{');
        var first = true;
        foreach (var field in Fields(value.GetType()))
        {
            if (!first)
                sb.Append(',');
            first = false;
            WriteString(sb, field.Name);
            sb.Append(':');
            Write(sb, field.GetValue(value));
        }
        sb.Append('}');
    }

    static void WriteString(StringBuilder sb, string s)
    {
        sb.Append('"');
        foreach (var c in s)
        {
            if (c == '"' || c == '\\')
                sb.Append('\\').Append(c);
            else if (c == '\n')
                sb.Append("\\n");
            else if (c < ' ')
                sb.Append("\\u").Append(((int)c).ToString("x4"));
            else
                sb.Append(c);
        }
        sb.Append('"');
    }
}
