using Harness.Core.Video;

namespace Harness.Tests;

public sealed class GyroIndexTests
{
    private sealed class Catalog : IMediaCatalog
    {
        public MediaEntry Find(string sourceRef) => new(sourceRef, 28, []);
    }

    [Fact]
    public void Gyro_is_optional_and_keyed_by_individual_source_and_interval()
    {
        var data = new Dictionary<string, GyroSample[]> { ["a.mp4"] = [new(8, 10, 120, 30)] };
        var gyro = new GyroIndex(data, new Catalog());
        Assert.Equal(30, gyro.Find("a.mp4", 8, 10)!.Jitter);
        Assert.Null(gyro.Find("b.mp4", 8, 10));
        Assert.Null(gyro.Find("a.mp4", 8, 12));
        data["a.mp4"] = [new(8, 10, 120, double.NaN)];
        Assert.Throws<InvalidDataException>(() => new GyroIndex(data, new Catalog()));
    }
}
