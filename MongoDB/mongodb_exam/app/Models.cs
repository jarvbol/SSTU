using MongoDB.Bson;
using MongoDB.Bson.Serialization.Attributes;

public sealed class Book
{
    [BsonId, BsonRepresentation(BsonType.ObjectId)]
    public string Id { get; set; } = ObjectId.GenerateNewId().ToString();

    [BsonElement("title")]
    public string Title { get; set; } = "";

    [BsonElement("author")]
    public string Author { get; set; } = "";

    [BsonElement("genre")]
    public string Genre { get; set; } = "";

    [BsonElement("year")]
    public int Year { get; set; }

    [BsonElement("copies")]
    public int Copies { get; set; }
}

public sealed class Loan
{
    [BsonId, BsonRepresentation(BsonType.ObjectId)]
    public string Id { get; set; } = ObjectId.GenerateNewId().ToString();

    [BsonElement("bookId")]
    public string BookId { get; set; } = "";

    [BsonElement("reader")]
    public string Reader { get; set; } = "";

    [BsonElement("loanDate")]
    public DateTime LoanDate { get; set; } = DateTime.UtcNow;

    [BsonElement("returned")]
    public bool Returned { get; set; }
}

public sealed record LoginRequest(string Username, string Password);
public sealed record BookInput(string Title, string Author, string Genre, int Year, int Copies);
public sealed record LoanInput(string BookId, string Reader, bool Returned);
