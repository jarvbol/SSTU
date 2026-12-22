using MongoDB.Bson;
using MongoDB.Driver;

// ЛР8. MongoDB + C# (консоль). Конкретно для учебной БД lab08_csharp.
var uri = Environment.GetEnvironmentVariable("MONGODB_URI") ?? "mongodb://127.0.0.1:27017";
var client = new MongoClient(uri); // один потокобезопасный MongoClient на приложение
var database = client.GetDatabase("lab08_csharp");
const string collName = "users";
await database.DropCollectionAsync(collName); // ТОЛЬКО учебная коллекция
await database.CreateCollectionAsync(collName);
var users = database.GetCollection<BsonDocument>(collName);

Console.WriteLine("=== ЛР8. Коллекции ===");
Console.WriteLine(string.Join(", ", await (await database.ListCollectionNamesAsync()).ToListAsync()));

// Вложенный документ, массив разных типов BSON.
var tom = new BsonDocument {
    { "Name", "Tom" }, { "Age", 24 },
    { "Languages", new BsonArray { "english", "french", "german" } },
    { "Address", new BsonDocument { { "City", "Saratov" }, { "Zip", "410000" } } }
};
Console.WriteLine($"BsonDocument[Name] = {tom["Name"]}, Contains Address? {tom.Contains("Address")}");
tom.Add("Active", true);
tom.AddRange(new BsonDocument { { "Department", "IT" }, { "Score", 95 } });
Console.WriteLine($"GetValue(Department) = {tom.GetValue("Department")}");
tom.Remove("Score");
await users.InsertOneAsync(tom);
await users.InsertManyAsync(new [] {
    new BsonDocument { {"Name", "Sam"}, {"Age", 30}, {"Languages", new BsonArray {"english", "german", "english"}} },
    new BsonDocument { {"Name", "Bob"}, {"Age", 20}, {"Languages", new BsonArray {"spanish"}} },
    new BsonDocument { {"Name", "Anna"}, {"Age", 19}, {"Languages", new BsonArray {"russian"}} }
});
Console.WriteLine("=== Find().ToListAsync() ===");
var all = await users.Find(FilterDefinition<BsonDocument>.Empty).Sort(Builders<BsonDocument>.Sort.Ascending("Name")).ToListAsync();
foreach (var user in all) Console.WriteLine(user.ToJson());

Console.WriteLine("=== FindAsync() / IAsyncCursor ===");
using (var cursor = await users.FindAsync(Builders<BsonDocument>.Filter.Gte("Age", 20))) {
    foreach (var user in await cursor.ToListAsync()) Console.WriteLine(user["Name"]);
}

Console.WriteLine("=== ReplaceOneAsync, UpdateOneAsync, UpdateManyAsync ===");
await users.ReplaceOneAsync(new BsonDocument("Name", "Bob"), new BsonDocument {
    {"Name", "Bob"}, {"Age", 21}, {"Languages", new BsonArray {"spanish", "english"}} });
await users.UpdateOneAsync(new BsonDocument("Name", "Tom"),
    Builders<BsonDocument>.Update.Set("Age", 25));
await users.UpdateManyAsync(Builders<BsonDocument>.Filter.Gte("Age", 20),
    Builders<BsonDocument>.Update.Set("Status", "adult"));

Console.WriteLine("=== Работа с полями и массивами ===");
var tomFilter = Builders<BsonDocument>.Filter.Eq("Name", "Tom");
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.Unset("Department"));
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.Push("Languages", "italian"));
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.AddToSet("Languages", "italian"));
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.PopLast("Languages"));
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.Pull("Languages", "german"));
await users.UpdateOneAsync(tomFilter, Builders<BsonDocument>.Update.PullAll("Languages", new [] {"english", "french"}));
Console.WriteLine((await users.Find(tomFilter).FirstOrDefaultAsync()).ToJson());

Console.WriteLine("=== FindOneAndReplaceAsync ===");
var anna = await users.FindOneAndReplaceAsync(
    new BsonDocument("Name", "Anna"),
    new BsonDocument { {"Name", "Anna"}, {"Age", 20}, {"Languages", new BsonArray {"russian", "english"}} },
    new FindOneAndReplaceOptions<BsonDocument> { ReturnDocument = ReturnDocument.After });
Console.WriteLine(anna.ToJson());

Console.WriteLine("=== DeleteOneAsync, DeleteManyAsync ===");
await users.DeleteOneAsync(new BsonDocument("Name", "Bob"));
await users.DeleteManyAsync(Builders<BsonDocument>.Filter.Lt("Age", 20));
var count = await users.CountDocumentsAsync(FilterDefinition<BsonDocument>.Empty);
if (count != 3) throw new Exception($"Expected 3 documents after deletes, got {count}");
Console.WriteLine($"ЛР8 выполнена: осталось {count} документа (Tom, Sam, Anna)");
// В методичке также рассматриваются RenameCollectionAsync и DropCollectionAsync:
// создаём временную коллекцию, переименовываем и удаляем — users НЕ трогаем.
await database.CreateCollectionAsync("scratch_before_rename");
await database.RenameCollectionAsync("scratch_before_rename", "scratch_after_rename");
await database.DropCollectionAsync("scratch_after_rename");
Console.WriteLine("Переименование и удаление вспомогательной коллекции выполнены.");
