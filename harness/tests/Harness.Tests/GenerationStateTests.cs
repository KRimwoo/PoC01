using Harness.Core.Generations;

namespace Harness.Tests;

public sealed class GenerationStateTests
{
    [Theory]
    [InlineData(GenerationState.Completed, true)]
    [InlineData(GenerationState.Failed, true)]
    [InlineData(GenerationState.Cancelled, true)]
    [InlineData(GenerationState.Accepted, false)]
    [InlineData(GenerationState.Searching, false)]
    public void Terminal_states_are_identified(GenerationState state, bool expected)
    {
        Assert.Equal(expected, GenerationStates.IsTerminal(state));
    }
}
