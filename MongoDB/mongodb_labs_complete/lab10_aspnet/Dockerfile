FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src
COPY MongoAsp.csproj ./
RUN dotnet restore MongoAsp.csproj
COPY . ./
RUN dotnet publish MongoAsp.csproj -c Release -o /out --no-restore
FROM mcr.microsoft.com/dotnet/aspnet:8.0
WORKDIR /app
COPY --from=build /out ./
EXPOSE 5005
ENV ASPNETCORE_URLS=http://0.0.0.0:5005
ENTRYPOINT ["dotnet", "MongoAsp.dll"]
