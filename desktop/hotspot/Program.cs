using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text.Json;
using Windows.Devices.WiFiDirect;

if (args.Contains("--smoke-test"))
    return 0;

var started = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
var clients = new ConcurrentDictionary<string, WiFiDirectDevice>();
try
{
    var publisher = new WiFiDirectAdvertisementPublisher();
    var listener = new WiFiDirectConnectionListener();
    listener.ConnectionRequested += async (sender, request) =>
    {
        try
        {
            using var connection = request.GetConnectionRequest();
            var id = connection.DeviceInformation.Id;
            var device = await WiFiDirectDevice.FromIdAsync(id);
            if (device is not null && !clients.TryAdd(id, device))
                device.Dispose();
        }
        catch (Exception error)
        {
            Console.Error.WriteLine($"Wi-Fi Direct client notification: {error.HResult:X8}");
        }
    };
    var ssid = "DIRECT-ZShare-" + Convert.ToHexString(RandomNumberGenerator.GetBytes(3));
    var passphrase = Convert.ToHexString(RandomNumberGenerator.GetBytes(12));
    var advertisement = publisher.Advertisement;
    advertisement.IsAutonomousGroupOwnerEnabled = true;
    advertisement.LegacySettings.IsEnabled = true;
    advertisement.LegacySettings.Ssid = ssid;
    advertisement.LegacySettings.Passphrase = new Windows.Security.Credentials.PasswordCredential
    {
        Password = passphrase
    };
    publisher.StatusChanged += (sender, status) =>
    {
        if (status.Status == WiFiDirectAdvertisementPublisherStatus.Started)
            started.TrySetResult();
        else if (status.Status == WiFiDirectAdvertisementPublisherStatus.Aborted)
            started.TrySetException(new InvalidOperationException(status.Error.ToString()));
    };
    publisher.Start();
    try
    {
        if (publisher.Status == WiFiDirectAdvertisementPublisherStatus.Started)
            started.TrySetResult();
        await started.Task.WaitAsync(TimeSpan.FromSeconds(12));
        Console.WriteLine(JsonSerializer.Serialize(new { ssid, passphrase }));
        await Console.In.ReadToEndAsync();
    }
    finally
    {
        publisher.Stop();
        foreach (var device in clients.Values)
            device.Dispose();
        GC.KeepAlive(listener);
    }
    return 0;
}
catch (Exception error)
{
    Console.WriteLine(JsonSerializer.Serialize(new { error = error.Message }));
    return 1;
}
