using System;
using UndertaleModLib;
using UndertaleModLib.Models;
using System.IO;
using System.Text;
using System.Linq;
using UndertaleModLib.Util;

EnsureDataLoaded();
string textureDir = Encoding.UTF8.GetString(Convert.FromBase64String("__TEXTURES_PATH_BASE64__"));
string codesDir = Encoding.UTF8.GetString(Convert.FromBase64String("__CODES_PATH_BASE64__"));
// The upstream texture importer addresses pages by numeric index, not name.
// Validate the page numbers and dimensions, but visual layout still needs game testing.
foreach (string file in Directory.GetFiles(textureDir, "*.png"))
{
    int index = int.Parse(Path.GetFileNameWithoutExtension(file));
    if (index < 0 || index >= Data.EmbeddedTextures.Count || Data.EmbeddedTextures[index] == null)
        throw new Exception("Missing target texture page " + index);
    var target = Data.EmbeddedTextures[index].TextureData.Image;
    var replacement = GMImage.FromPng(File.ReadAllBytes(file));
    if (target.Width != replacement.Width || target.Height != replacement.Height)
        throw new Exception("Texture dimensions do not match at page " + index);
}
foreach (string file in Directory.GetFiles(codesDir, "*.gml"))
{
    string name = Path.GetFileNameWithoutExtension(file);
    if (Data.Code.ByName(name) == null)
        throw new Exception("Missing Linux code entry " + name);
}
foreach (string name in new[]{"spr_6hope", "spr_wordfall2", "spr_wordfall3", "spr_wordfall4", "spr_wordfall5"})
{
    var sprite = Data.Sprites.ByName(name);
    if (sprite == null || sprite.Textures.Count != 1 || sprite.Textures[0].Texture == null)
        throw new Exception("Missing or ambiguous sprite: " + name);
}
if (Data.Fonts.ByName("fnt_curs") == null || Data.Sounds.ByName("snd_wonderfulidea") == null)
    throw new Exception("Missing expected font or sound resource.");
ScriptMessage("[LINUX-PORT] PREFLIGHT_OK");
