using MongoDB.Bson;
using MongoDB.Bson.Serialization.Attributes;
using MongoDB.Driver;

// ЛР10. ASP.NET Core Minimal API + MongoDB + статический JS UI.
var builder = WebApplication.CreateBuilder(args);
var mongoUri = Environment.GetEnvironmentVariable("MONGODB_URI") ?? "mongodb://127.0.0.1:27017";

// Единственный MongoClient и IMongoDatabase через DI.
builder.Services.AddSingleton(new MongoClient(mongoUri));
builder.Services.AddSingleton<IMongoDatabase>(sp =>
    sp.GetRequiredService<MongoClient>().GetDatabase("lab10_aspnet"));
builder.Services.AddSingleton<IMongoCollection<Person>>(sp =>
    sp.GetRequiredService<IMongoDatabase>().GetCollection<Person>("users"));

var app = builder.Build();
app.UseDefaultFiles();
app.UseStaticFiles();

app.MapGet("/api/users", async (IMongoCollection<Person> users) =>
    Results.Ok(await users.Find(Builders<Person>.Filter.Empty)
        .SortBy(p => p.Name).ToListAsync()));

app.MapGet("/api/users/{id}", async (string id, IMongoCollection<Person> users) => {
    if (!ObjectId.TryParse(id, out _)) return Results.BadRequest(new {message = "Некорректный ObjectId"});
    var user = await users.Find(p => p.Id == id).FirstOrDefaultAsync();
    return user is null ? Results.NotFound(new {message = "Пользователь не найден"}) : Results.Ok(user);
});

app.MapPost("/api/users", async (PersonInput data, IMongoCollection<Person> users) => {
    if (string.IsNullOrWhiteSpace(data.Name) || data.Age < 0 || data.Age > 130)
        return Results.BadRequest(new {message = "Имя обязательно; возраст: 0–130"});
    var person = new Person {Id = ObjectId.GenerateNewId().ToString(), Name = data.Name.Trim(), Age = data.Age};
    await users.InsertOneAsync(person);
    return Results.Created($"/api/users/{person.Id}", person);
});

// REST PUT /api/users/{id} — изменение существующего документа.
app.MapPut("/api/users/{id}", async (string id, PersonInput data, IMongoCollection<Person> users) => {
    if (!ObjectId.TryParse(id, out _)) return Results.BadRequest(new {message = "Некорректный ObjectId"});
    if (string.IsNullOrWhiteSpace(data.Name) || data.Age < 0 || data.Age > 130)
        return Results.BadRequest(new {message = "Имя обязательно; возраст: 0–130"});
    var update = Builders<Person>.Update.Set(p => p.Name, data.Name.Trim()).Set(p => p.Age, data.Age);
    var result = await users.UpdateOneAsync(p => p.Id == id, update);
    if (result.MatchedCount == 0) return Results.NotFound(new {message = "Пользователь не найден"});
    return Results.Ok(await users.Find(p => p.Id == id).FirstAsync());
});

// Совместимость с примером методички: PUT /api/users с полем id в теле.
app.MapPut("/api/users", async (PersonUpdateInput data, IMongoCollection<Person> users) => {
    if (string.IsNullOrWhiteSpace(data.Id) || !ObjectId.TryParse(data.Id, out _))
        return Results.BadRequest(new {message = "Некорректный ObjectId"});
    if (string.IsNullOrWhiteSpace(data.Name) || data.Age < 0 || data.Age > 130)
        return Results.BadRequest(new {message = "Имя обязательно; возраст: 0–130"});
    var update = Builders<Person>.Update.Set(p => p.Name, data.Name.Trim()).Set(p => p.Age, data.Age);
    var result = await users.UpdateOneAsync(p => p.Id == data.Id, update);
    if (result.MatchedCount == 0) return Results.NotFound(new {message = "Пользователь не найден"});
    return Results.Ok(await users.Find(p => p.Id == data.Id).FirstAsync());
});

app.MapDelete("/api/users/{id}", async (string id, IMongoCollection<Person> users) => {
    if (!ObjectId.TryParse(id, out _)) return Results.BadRequest(new {message = "Некорректный ObjectId"});
    var removed = await users.FindOneAndDeleteAsync(p => p.Id == id);
    return removed is null ? Results.NotFound(new {message = "Пользователь не найден"}) : Results.Ok(removed);
});

app.Run();

public sealed class Person {
    [BsonId]
    [BsonRepresentation(BsonType.ObjectId)]
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public int Age { get; set; }
}
public sealed record PersonInput(string Name, int Age);
public sealed record PersonUpdateInput(string Id, string Name, int Age);
