using System;
using UndertaleModLib;
using UndertaleModLib.Models;

EnsureDataLoaded();
var cursor = Data.Fonts.ByName("fnt_curs");
if (cursor == null) throw new Exception("Cursor font missing.");
cursor.ScaleX = 1.5f;
cursor.ScaleY = 1.5f;

// Automates the manual sprite geometry corrections documented in Minio's v4 README.
void SetSprite(string name, ushort sx, ushort sy, ushort width, ushort height,
               ushort tx, ushort ty, ushort bw, ushort bh)
{
    var sprite = Data.Sprites.ByName(name);
    if (sprite == null || sprite.Textures.Count != 1 || sprite.Textures[0].Texture == null)
        throw new Exception("Missing or ambiguous sprite: " + name);
    var item = sprite.Textures[0].Texture;
    item.SourceX = sx; item.SourceY = sy;
    item.SourceWidth = width; item.SourceHeight = height;
    item.TargetX = tx; item.TargetY = ty;
    item.TargetWidth = width; item.TargetHeight = height;
    item.BoundingWidth = bw; item.BoundingHeight = bh;
}
SetSprite("spr_6hope", 980, 1008, 42, 14, 1, 1, 43, 15);
SetSprite("spr_wordfall2", 992, 1984, 32, 15, 3, 1, 37, 17);
SetSprite("spr_wordfall3", 1008, 2000, 16, 15, 2, 2, 20, 19);
SetSprite("spr_wordfall4", 992, 2016, 32, 15, 2, 1, 35, 17);
SetSprite("spr_wordfall5", 976, 2032, 48, 15, 2, 1, 50, 17);
ScriptMessage("[LINUX-PORT] METADATA_OK");
