using System.Security.Cryptography;
using MongoDB.Bson;
using MongoDB.Driver;
using MongoDB.Driver.GridFS;

// ЛР 9. Загрузка, поиск, скачивание, новая версия и удаление файлов GridFS.
var uri = Environment.GetEnvironmentVariable("MONGODB_URI") ?? "mongodb://127.0.0.1:27017";
var client = new MongoClient(uri);
var database = client.GetDatabase("lab09_gridfs");
var bucket = new GridFSBucket(database); // fs.files и fs.chunks
var outputDir = Path.Combine(Environment.CurrentDirectory, "output");
Directory.CreateDirectory(outputDir);

// Если путь не передали, создаём бинарный учебный образец > 64 КБ,
// чтобы физически получить несколько chunks в fs.chunks.
string input;
if (args.Length > 0) {
    input = Path.GetFullPath(args[0]);
    if (!File.Exists(input)) throw new FileNotFoundException("Переданный файл не существует", input);
} else {
    input = Path.Combine(outputDir, "sample_input.bin");
    var sample = Enumerable.Range(0, 220_000).Select(i => (byte)((i * 17 + 31) % 256)).ToArray();
    await File.WriteAllBytesAsync(input, sample);
}
var filename = Path.GetFileName(input);
var filesFilter = Builders<GridFSFileInfo>.Filter.Eq(x => x.Filename, filename);
// Переисполнение: очищаем только собственные версии filename в учебной GridFS-БД.
using (var prevCursor = await bucket.FindAsync(filesFilter)) {
    foreach (var prev in await prevCursor.ToListAsync()) await bucket.DeleteAsync(prev.Id);
}
var options = new GridFSUploadOptions {
    ChunkSizeBytes = 64 * 1024,
    Metadata = new BsonDocument { {"lab", 9}, {"description", "original"}, {"source", filename} }
};
ObjectId firstId;
await using (var stream = File.OpenRead(input)) {
    firstId = await bucket.UploadFromStreamAsync(filename, stream, options);
}
Console.WriteLine($"Загружено {filename}, _id: {firstId}");
using (var cursor = await bucket.FindAsync(filesFilter)) {
    foreach (var file in await cursor.ToListAsync())
        Console.WriteLine($"Найдено: {file.Filename}, bytes={file.Length}, chunksize={file.ChunkSizeBytes}, id={file.Id}");
}
// Скачать из MongoDB по id в локальный файл.
var downloaded = Path.Combine(outputDir, "downloaded_" + filename);
await using (var outStream = File.Create(downloaded)) {
    await bucket.DownloadToStreamAsync(firstId, outStream);
}
var sourceHash = Convert.ToHexString(SHA256.HashData(await File.ReadAllBytesAsync(input)));
var destHash = Convert.ToHexString(SHA256.HashData(await File.ReadAllBytesAsync(downloaded)));
if (sourceHash != destHash) throw new Exception("SHA256 downloaded file doesn't match original");
Console.WriteLine($"Скачан {downloaded}, SHA256 совпадает: {sourceHash}");

// GridFS файл неизменяемый: "замена" = новая загрузка с новым _id + удаление старой версии.
// Сохраняем тот же размер файла и меняем первый байт.
var replacement = await File.ReadAllBytesAsync(input);
replacement[0] ^= 0xFF;
var secondId = await bucket.UploadFromBytesAsync(filename, replacement,
    new GridFSUploadOptions {ChunkSizeBytes = 64 * 1024,
        Metadata = new BsonDocument { {"lab", 9}, {"description", "replacement"} }});
await bucket.DeleteAsync(firstId);
var actualReplacement = await bucket.DownloadAsBytesAsync(secondId);
if (!replacement.SequenceEqual(actualReplacement)) throw new Exception("Replacement failed");
Console.WriteLine($"Заменено новой версией: {firstId} -> {secondId}");

// Отдельный демонстрационный файл действительно удаляем по ID.
var tempId = await bucket.UploadFromBytesAsync("to_delete.tmp", new byte[]{1, 2, 3});
await bucket.DeleteAsync(tempId);
using (var cursor = await bucket.FindAsync(filesFilter)) {
    var entries = await cursor.ToListAsync();
    if (entries.Count != 1) throw new Exception("After replacement expected one file version");
}
var chunksCount = await database.GetCollection<BsonDocument>("fs.chunks")
    .CountDocumentsAsync(Builders<BsonDocument>.Filter.Eq("files_id", secondId));
Console.WriteLine($"ЛР9 выполнена: fs.files=1 файл '{filename}', fs.chunks={chunksCount} сегмента; временный файл удалён.");
