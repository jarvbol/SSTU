using System.Collections.Concurrent;
using System.Security.Cryptography;
using MongoDB.Bson;
using MongoDB.Driver;

const string databaseName = "library_exam";
const string cookieName = "exam_session";
var mongoUri = Environment.GetEnvironmentVariable("MONGO_URI") ?? "mongodb://127.0.0.1:27019";
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

var sessions = new ConcurrentDictionary<string, ActiveSession>();

app.Use(async (http, next) =>
{
    http.Response.Headers.CacheControl = "no-store";
    await next();
});
app.UseDefaultFiles();
app.UseStaticFiles();

app.MapPost("/api/login", async (HttpContext http, LoginRequest request) =>
{
    if (string.IsNullOrWhiteSpace(request.Username) ||
        string.IsNullOrWhiteSpace(request.Password) ||
        request.Username.Length > 80)
        return Results.BadRequest(new { error = "Укажите логин и пароль" });

    var username = request.Username.Trim();
    try
    {
        var settings = MongoClientSettings.FromConnectionString(mongoUri);
        settings.Credential = MongoCredential.CreateCredential(databaseName, username, request.Password);
        settings.ServerSelectionTimeout = TimeSpan.FromSeconds(5);
        var client = new MongoClient(settings);
        var database = client.GetDatabase(databaseName);
        await database.RunCommandAsync<BsonDocument>(new BsonDocument("ping", 1));

        var token = Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        sessions[token] = new ActiveSession(username, database, DateTimeOffset.UtcNow.AddHours(2));
        http.Response.Cookies.Append(cookieName, token, new CookieOptions
        {
            HttpOnly = true,
            SameSite = SameSiteMode.Strict,
            Secure = http.Request.IsHttps,
            Path = "/",
            MaxAge = TimeSpan.FromHours(2)
        });
        return Results.Ok(new { username, message = "Подключение установлено" });
    }
    catch (MongoAuthenticationException)
    {
        return Results.Json(new { error = "Неверный логин или пароль MongoDB" }, statusCode: 401);
    }
    catch (MongoException)
    {
        return Results.Json(new { error = "Не удалось подключиться к MongoDB. Проверьте контейнер" }, statusCode: 503);
    }
});

app.MapGet("/api/session", (HttpContext http) =>
{
    var session = FindSession(http);
    return session is null ? Results.Unauthorized() : Results.Ok(new { username = session.Username });
});

app.MapPost("/api/logout", (HttpContext http) =>
{
    if (http.Request.Cookies.TryGetValue(cookieName, out var token)) sessions.TryRemove(token, out _);
    http.Response.Cookies.Delete(cookieName);
    return Results.Ok(new { message = "Сеанс завершён" });
});

app.MapGet("/api/books", (Func<HttpContext, Task<IResult>>)((HttpContext http) => Authorized(http, async db =>
{
    var data = await db.GetCollection<Book>("books").Find(Builders<Book>.Filter.Empty)
        .SortBy(x => x.Title).ToListAsync();
    return Results.Ok(data);
})));

app.MapPost("/api/books", (HttpContext http, BookInput input) => Authorized(http, async db =>
{
    if (!ValidBook(input)) return Results.BadRequest(new { error = "Заполните название, автора, жанр, год (1500–2026) и количество экземпляров (неотрицательное)" });
    var book = new Book
    {
        Title = input.Title.Trim(),
        Author = input.Author.Trim(),
        Genre = input.Genre.Trim(),
        Year = input.Year,
        Copies = input.Copies
    };
    await db.GetCollection<Book>("books").InsertOneAsync(book);
    return Results.Created($"/api/books/{book.Id}", book);
}));

app.MapPut("/api/books/{id}", (HttpContext http, string id, BookInput input) => Authorized(http, async db =>
{
    if (!ObjectId.TryParse(id, out _) || !ValidBook(input))
        return Results.BadRequest(new { error = "Некорректные данные книги" });
    var update = Builders<Book>.Update.Set(x => x.Title, input.Title.Trim())
        .Set(x => x.Author, input.Author.Trim())
        .Set(x => x.Genre, input.Genre.Trim())
        .Set(x => x.Year, input.Year)
        .Set(x => x.Copies, input.Copies);
    var result = await db.GetCollection<Book>("books")
        .UpdateOneAsync(x => x.Id == id, update);
    return result.MatchedCount == 0 ? Results.NotFound(new { error = "Книга не найдена" }) : Results.Ok(new { message = "Книга изменена" });
}));

app.MapDelete("/api/books/{id}", (HttpContext http, string id) => Authorized(http, async db =>
{
    if (!ObjectId.TryParse(id, out _)) return Results.BadRequest(new { error = "Некорректный идентификатор" });
    var loans = await db.GetCollection<Loan>("loans").CountDocumentsAsync(x => x.BookId == id);
    if (loans > 0) return Results.Conflict(new { error = "Для книги есть выдачи. Сначала удалите их" });
    var result = await db.GetCollection<Book>("books").DeleteOneAsync(x => x.Id == id);
    return result.DeletedCount == 0 ? Results.NotFound(new { error = "Книга не найдена" }) : Results.Ok(new { message = "Книга удалена" });
}));

app.MapGet("/api/loans", (Func<HttpContext, Task<IResult>>)((HttpContext http) => Authorized(http, async db =>
{
    var data = await db.GetCollection<Loan>("loans").Find(Builders<Loan>.Filter.Empty)
        .SortByDescending(x => x.LoanDate).ToListAsync();
    return Results.Ok(data);
})));

app.MapPost("/api/loans", (HttpContext http, LoanInput input) => Authorized(http, async db =>
{
    if (!ValidLoan(input)) return Results.BadRequest(new { error = "Укажите существующую книгу и читателя" });
    var exists = await db.GetCollection<Book>("books").CountDocumentsAsync(x => x.Id == input.BookId);
    if (exists == 0) return Results.BadRequest(new { error = "Книга не найдена" });
    var loan = new Loan { BookId = input.BookId, Reader = input.Reader.Trim(), Returned = input.Returned };
    await db.GetCollection<Loan>("loans").InsertOneAsync(loan);
    return Results.Created($"/api/loans/{loan.Id}", loan);
}));

app.MapPut("/api/loans/{id}", (HttpContext http, string id, LoanInput input) => Authorized(http, async db =>
{
    if (!ObjectId.TryParse(id, out _) || !ValidLoan(input))
        return Results.BadRequest(new { error = "Некорректные данные выдачи" });
    var exists = await db.GetCollection<Book>("books").CountDocumentsAsync(x => x.Id == input.BookId);
    if (exists == 0) return Results.BadRequest(new { error = "Книга не найдена" });
    var update = Builders<Loan>.Update.Set(x => x.BookId, input.BookId)
        .Set(x => x.Reader, input.Reader.Trim())
        .Set(x => x.Returned, input.Returned);
    var result = await db.GetCollection<Loan>("loans").UpdateOneAsync(x => x.Id == id, update);
    return result.MatchedCount == 0 ? Results.NotFound(new { error = "Выдача не найдена" }) : Results.Ok(new { message = "Выдача изменена" });
}));

app.MapDelete("/api/loans/{id}", (HttpContext http, string id) => Authorized(http, async db =>
{
    if (!ObjectId.TryParse(id, out _)) return Results.BadRequest(new { error = "Некорректный идентификатор" });
    var result = await db.GetCollection<Loan>("loans").DeleteOneAsync(x => x.Id == id);
    return result.DeletedCount == 0 ? Results.NotFound(new { error = "Выдача не найдена" }) : Results.Ok(new { message = "Выдача удалена" });
}));

app.MapGet("/api/reports/{kind}", (HttpContext http, string kind, string? q) =>
    Authorized(http, db => Reports.Run(db, kind, q)));


app.MapGet("/api/indexes", (Func<HttpContext, Task<IResult>>)((HttpContext http) => Authorized(http, async db =>
{
    var rows = new List<object>();
    foreach (var collectionName in new[] { "books", "loans" })
    {
        using var cursor = await db.GetCollection<BsonDocument>(collectionName).Indexes.ListAsync();
        foreach (var index in await cursor.ToListAsync())
        {
            rows.Add(new
            {
                collection = collectionName,
                name = index["name"].AsString,
                keys = index["key"].ToJson()
            });
        }
    }
    return Results.Ok(rows);
})));


app.MapPost("/api/admin/validation", (Func<HttpContext, Task<IResult>>)((HttpContext http) => Authorized(http, async db =>
{
    var schema = new BsonDocument {
        {"bsonType", "object"},
        {"required", new BsonArray {"title", "author", "genre", "year", "copies"}},
        {"properties", new BsonDocument {
            {"title", new BsonDocument { {"bsonType", "string"}, {"minLength", 1} }},
            {"author", new BsonDocument { {"bsonType", "string"}, {"minLength", 1} }},
            {"genre", new BsonDocument { {"bsonType", "string"}, {"minLength", 1} }},
            {"year", new BsonDocument { {"bsonType", "number"}, {"minimum", 1500} }},
            {"copies", new BsonDocument { {"bsonType", "number"}, {"minimum", 0} }}
        }}
    };
    await db.RunCommandAsync<BsonDocument>(new BsonDocument {
        {"collMod", "books"},
        {"validator", new BsonDocument("$jsonSchema", schema)},
        {"validationLevel", "strict"},
        {"validationAction", "error"}
    });
    return Results.Ok(new { message = "Правила JSON Schema установлены для books (collMod)" });
})));

app.Run();

ActiveSession? FindSession(HttpContext http)
{
    if (!http.Request.Cookies.TryGetValue(cookieName, out var token)) return null;
    if (!sessions.TryGetValue(token, out var session)) return null;
    if (session.Expires > DateTimeOffset.UtcNow) return session;
    sessions.TryRemove(token, out _);
    return null;
}

async Task<IResult> Authorized(HttpContext http, Func<IMongoDatabase, Task<IResult>> action)
{
    var session = FindSession(http);
    if (session is null) return Results.Unauthorized();
    try { return await action(session.Database); }
    catch (MongoCommandException ex) when (ex.Code == 13)
    {
        return Results.Json(new { error = "MongoDB: Unauthorized (код 13). Для операции недостаточно прав" }, statusCode: 403);
    }
    catch (MongoWriteException ex) when (ex.WriteError?.Code == 13)
    {
        return Results.Json(new { error = "MongoDB: Unauthorized (код 13). Для операции недостаточно прав" }, statusCode: 403);
    }
    catch (MongoWriteException ex) when (ex.WriteError?.Code == 121)
    {
        return Results.BadRequest(new { error = "Данные не соответствуют правилам валидации MongoDB" });
    }
    catch (MongoWriteException ex) when (ex.WriteError?.Code == 11000)
    {
        return Results.Conflict(new { error = "Нарушена уникальность значения (индекс)" });
    }
    catch (MongoAuthenticationException)
    {
        return Results.Json(new { error = "Учётные данные MongoDB больше не действуют" }, statusCode: 401);
    }
    catch (MongoException)
    {
        return Results.Json(new { error = "Ошибка обращения к MongoDB" }, statusCode: 503);
    }
}

static bool ValidBook(BookInput x) =>
    !string.IsNullOrWhiteSpace(x.Title) && x.Title.Length <= 150 &&
    !string.IsNullOrWhiteSpace(x.Author) && x.Author.Length <= 150 &&
    !string.IsNullOrWhiteSpace(x.Genre) && x.Genre.Length <= 80 &&
    x.Year >= 1500 && x.Year <= 2026 && x.Copies >= 0;

static bool ValidLoan(LoanInput x) =>
    ObjectId.TryParse(x.BookId, out _) &&
    !string.IsNullOrWhiteSpace(x.Reader) && x.Reader.Length <= 120;

public sealed record ActiveSession(string Username, IMongoDatabase Database, DateTimeOffset Expires);
