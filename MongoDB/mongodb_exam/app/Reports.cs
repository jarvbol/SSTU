using System.Text.RegularExpressions;
using MongoDB.Bson;
using MongoDB.Driver;

public static class Reports
{
    public static async Task<IResult> Run(IMongoDatabase db, string kind, string? q)
    {
        var books = db.GetCollection<Book>("books");
        var loans = db.GetCollection<Loan>("loans");
        q = (q ?? "").Trim();
        if (q.Length > 80) return Results.BadRequest(new { error = "Строка поиска слишком длинная" });


        switch (kind)
        {
            case "by-title":
                {
                    var filter = Builders<Book>.Filter.Regex(x => x.Title,
                        new BsonRegularExpression("^" + Regex.Escape(q)));
                    var rows = await books.Find(filter).SortBy(x => x.Title).Limit(100).ToListAsync();
                    return Results.Ok(rows);
                }
            case "by-genre":
                {
                    var filter = string.IsNullOrEmpty(q)
                        ? Builders<Book>.Filter.Empty
                        : Builders<Book>.Filter.Eq(x => x.Genre, q);
                    var rows = await books.Find(filter).SortByDescending(x => x.Year).Limit(100).ToListAsync();
                    return Results.Ok(rows);
                }
            case "by-reader":
                {
                    var filter = Builders<Loan>.Filter.Regex(x => x.Reader,
                        new BsonRegularExpression("^" + Regex.Escape(q)));
                    var rows = await loans.Find(filter).SortByDescending(x => x.LoanDate).Limit(100).ToListAsync();
                    return Results.Ok(rows);
                }
        }

        if (kind == "genre-stats")
        {
            var stages = new[]
            {
                new BsonDocument("$group", new BsonDocument
                {
                    {"_id", "$genre"},
                    {"count", new BsonDocument("$sum", 1)},
                    {"totalCopies", new BsonDocument("$sum", "$copies")},
                    {"avgYear", new BsonDocument("$avg", "$year")}
                }),
                new BsonDocument("$sort", new BsonDocument("_id", 1))
            };
            var data = await db.GetCollection<BsonDocument>("books")
                .Aggregate<BsonDocument>(stages).ToListAsync();
            return Results.Ok(data.Select(x => new
            {
                genre = x["_id"].AsString,
                count = x["count"].ToInt32(),
                totalCopies = x["totalCopies"].ToInt32(),
                avgYear = Math.Round(x["avgYear"].ToDouble(), 1)
            }));
        }
        if (kind == "status-stats")
        {
            var stages = new[]
            {
                new BsonDocument("$group", new BsonDocument
                {
                    {"_id", "$returned"},
                    {"count", new BsonDocument("$sum", 1)}
                }),
                new BsonDocument("$sort", new BsonDocument("_id", 1))
            };
            var data = await db.GetCollection<BsonDocument>("loans")
                .Aggregate<BsonDocument>(stages).ToListAsync();
            return Results.Ok(data.Select(x => new
            {
                status = x["_id"].AsBoolean ? "Возвращена" : "На руках",
                count = x["count"].ToInt32()
            }));
        }
        if (kind == "reader-stats")
        {
            var stages = new[]
            {
                new BsonDocument("$group", new BsonDocument
                {
                    {"_id", "$reader"},
                    {"count", new BsonDocument("$sum", 1)},
                    {"active", new BsonDocument("$sum", new BsonDocument("$cond",
                        new BsonArray {"$returned", 0, 1}))}
                }),
                new BsonDocument("$sort", new BsonDocument("_id", 1))
            };
            var data = await db.GetCollection<BsonDocument>("loans")
                .Aggregate<BsonDocument>(stages).ToListAsync();
            return Results.Ok(data.Select(x => new
            {
                reader = x["_id"].AsString,
                totalLoans = x["count"].ToInt32(),
                activeLoans = x["active"].ToInt32()
            }));
        }
        return Results.NotFound(new { error = "Неизвестный отчёт" });
    }
}
